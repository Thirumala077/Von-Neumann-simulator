"""Unit tests for the Indian Rail Ticketing Cache-Memory & I/O Simulator."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from cache import Cache, CacheConfig, CacheConfigError, CacheHierarchy
from floating_point import InvalidFeeInputError, calculate_fees
from io_models import compare_io_techniques
from parallel_engine import amdahls_speedup, run_experiments, run_simulation
from virtual_memory import InvalidVirtualAddressError, VMConfig, VirtualMemoryUnit
from workload import WorkloadConfig, WorkloadGenerator


class TestCache(unittest.TestCase):
    def test_invalid_cache_configs(self) -> None:
        with self.assertRaises(CacheConfigError):
            CacheConfig(size_bytes=12000, block_size=32, associativity=4).validate()
        with self.assertRaises(CacheConfigError):
            CacheConfig(size_bytes=16384, block_size=24, associativity=4).validate()
        with self.assertRaises(CacheConfigError):
            CacheConfig(size_bytes=256, block_size=64, associativity=8).validate()

    def test_lru_and_writeback(self) -> None:
        c = Cache(CacheConfig(size_bytes=128, block_size=32, associativity=2, replacement="LRU", write_policy="write-back"))
        # 4 blocks total, 2 sets (index 0 and 1). Index 0 addresses: 0, 64, 128
        self.assertFalse(c.access(0, is_write=True))
        self.assertFalse(c.access(64, is_write=False))
        self.assertTrue(c.access(0, is_write=False))  # touches 0, making 64 LRU
        self.assertFalse(c.access(128, is_write=False))  # evicts 64 (clean)
        self.assertEqual(c.writebacks, 0)
        self.assertFalse(c.access(192, is_write=False))  # evicts 0 (dirty)
        self.assertEqual(c.writebacks, 1)


class TestVirtualMemory(unittest.TestCase):
    def test_tlb_page_table_and_invalid_address(self) -> None:
        vm = VirtualMemoryUnit(VMConfig(page_size_bytes=4096, num_frames=4, tlb_entries=2))
        p1 = vm.translate(0x0000_1234)
        p2 = vm.translate(0x0000_1234)
        self.assertEqual(p1, p2)
        self.assertEqual(vm.tlb_hits, 1)
        self.assertEqual(vm.page_faults, 1)

        with self.assertRaises(InvalidVirtualAddressError):
            vm.translate(-1)
        self.assertEqual(vm.invalid_accesses, 1)


class TestFloatingPoint(unittest.TestCase):
    def test_table6_fee_rounding(self) -> None:
        report = calculate_fees(1245.50, 0.05, 0.30, 0.25)
        self.assertEqual(len(report.components), 5)
        self.assertAlmostEqual(report.components[0].fp32_value, 1245.5, places=4)
        self.assertGreater(report.components[1].absolute_error, 0.0)
        self.assertLess(report.components[3].absolute_error, 1e-3)

    def test_invalid_and_overflow_inputs(self) -> None:
        with self.assertRaises(InvalidFeeInputError):
            calculate_fees(-100, 0.05, 0.30, 0.25)
        with self.assertRaises(InvalidFeeInputError):
            calculate_fees("abc", 0.05, 0.30, 0.25)
        with self.assertRaises(OverflowError):
            calculate_fees(1e40, 0.05, 0.30, 0.25)


class TestIOAndSimulation(unittest.TestCase):
    def test_dma_saves_about_98_7_percent(self) -> None:
        rows = compare_io_techniques(1024)
        dma_cs = [r for r in rows if "Cycle-Stealing" in r.technique][0]
        self.assertAlmostEqual(dma_cs.cpu_saved_pct, 98.71, places=1)

    def test_seeded_simulation_reproducible_and_experiments(self) -> None:
        wl = WorkloadConfig(mode="peak", trace_length=5_000, num_threads=2, seed=42)
        r1 = run_simulation(wl, CacheConfig(), CacheConfig(size_bytes=256 * 1024, block_size=64, associativity=8), VMConfig())
        r2 = run_simulation(wl, CacheConfig(), CacheConfig(size_bytes=256 * 1024, block_size=64, associativity=8), VMConfig())
        self.assertEqual(r1.l1_hit_rate, r2.l1_hit_rate)
        self.assertGreater(r1.amat, 1.0)
        self.assertGreater(amdahls_speedup(8, 0.9), 4.0)

        exps = run_experiments(trace_length=4_000)
        self.assertEqual(len(exps["mapping"]), 5)
        self.assertEqual(len(exps["block_size"]), 4)


if __name__ == "__main__":
    unittest.main()
