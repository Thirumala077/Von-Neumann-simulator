"""Multi-level L1/L2 cache simulator with configurable mapping, replacement, and write policies."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import math
import random
from typing import Dict, Optional


class CacheConfigError(ValueError):
    """Raised when cache parameters are invalid (e.g. not a power of two)."""


def _is_power_of_two(n: int) -> bool:
    return n > 0 and (n & (n - 1)) == 0


@dataclass
class CacheConfig:
    """Parameters defining a single cache level."""

    size_bytes: int = 16 * 1024
    block_size: int = 32
    associativity: int = 4  # 1 = direct, N = N-way, size/block = fully associative
    replacement: str = "LRU"  # "FIFO", "LRU", "RANDOM"
    write_policy: str = "write-back"  # "write-through" or "write-back"
    hit_time: float = 1.0
    seed: int = 42

    def validate(self) -> None:
        if not _is_power_of_two(self.size_bytes):
            raise CacheConfigError(f"Cache size ({self.size_bytes}) must be a power of two.")
        if not _is_power_of_two(self.block_size):
            raise CacheConfigError(f"Block size ({self.block_size}) must be a power of two.")
        if self.block_size > self.size_bytes:
            raise CacheConfigError("Block size cannot exceed total cache size.")
        num_blocks = self.size_bytes // self.block_size
        if self.associativity <= 0 or self.associativity > num_blocks:
            raise CacheConfigError(
                f"Associativity ({self.associativity}) must be between 1 and {num_blocks}."
            )
        if not _is_power_of_two(self.associativity):
            raise CacheConfigError(f"Associativity ({self.associativity}) must be a power of two.")
        if self.replacement.upper() not in ("FIFO", "LRU", "RANDOM"):
            raise CacheConfigError("Replacement policy must be FIFO, LRU, or RANDOM.")
        if self.write_policy.lower() not in ("write-through", "write-back"):
            raise CacheConfigError("Write policy must be 'write-through' or 'write-back'.")


@dataclass
class _Line:
    dirty: bool = False


class Cache:
    """Configurable set-associative cache (covers direct-mapped and fully associative)."""

    def __init__(self, config: CacheConfig) -> None:
        config.validate()
        self.config = config
        self.num_blocks = config.size_bytes // config.block_size
        self.num_sets = self.num_blocks // config.associativity
        self.offset_bits = int(math.log2(config.block_size))
        self.index_bits = int(math.log2(self.num_sets)) if self.num_sets > 1 else 0
        self.tag_bits = 32 - self.index_bits - self.offset_bits

        self.replacement = config.replacement.upper()
        self.write_back = config.write_policy.lower() == "write-back"
        self.rng = random.Random(config.seed)

        # OrderedDict per set preserves insertion/recency order for FIFO and LRU
        self.sets: list[OrderedDict[int, _Line]] = [OrderedDict() for _ in range(self.num_sets)]
        self.hits = 0
        self.misses = 0
        self.writebacks = 0
        self.write_throughs = 0

    def split_address(self, address: int) -> tuple[int, int, int]:
        """Split 32-bit address into (tag, index, offset)."""
        offset = address & ((1 << self.offset_bits) - 1)
        if self.index_bits > 0:
            index = (address >> self.offset_bits) & ((1 << self.index_bits) - 1)
        else:
            index = 0
        tag = address >> (self.offset_bits + self.index_bits)
        return tag, index, offset

    def access(self, address: int, is_write: bool = False) -> bool:
        """Access the cache. Returns True on hit, False on miss."""
        tag, index, _ = self.split_address(address)
        cache_set = self.sets[index]

        if tag in cache_set:
            self.hits += 1
            if self.replacement == "LRU":
                cache_set.move_to_end(tag)
            if is_write:
                if self.write_back:
                    cache_set[tag].dirty = True
                else:
                    self.write_throughs += 1
            return True

        self.misses += 1
        if len(cache_set) == self.config.associativity:
            if self.replacement == "RANDOM":
                victim_tag = self.rng.choice(list(cache_set.keys()))
                victim = cache_set.pop(victim_tag)
            else:
                # FIFO and LRU both evict the oldest/least-recent item at the front
                _, victim = cache_set.popitem(last=False)
            if self.write_back and victim.dirty:
                self.writebacks += 1

        if is_write and not self.write_back:
            self.write_throughs += 1

        cache_set[tag] = _Line(dirty=(is_write and self.write_back))
        return False

    @property
    def total_accesses(self) -> int:
        return self.hits + self.misses

    @property
    def hit_rate(self) -> float:
        return (self.hits / self.total_accesses) if self.total_accesses > 0 else 0.0

    @property
    def miss_rate(self) -> float:
        return (self.misses / self.total_accesses) if self.total_accesses > 0 else 0.0


class CacheHierarchy:
    """Two-level cache hierarchy (private L1 per thread, shared L2) with AMAT & CPI."""

    def __init__(
        self,
        l1_config: CacheConfig,
        l2_config: CacheConfig,
        num_threads: int = 1,
        base_cpi: float = 1.0,
        mem_accesses_per_instr: float = 0.35,
    ) -> None:
        self.l1_caches = [Cache(l1_config) for _ in range(num_threads)]
        self.l2_cache = Cache(l2_config)
        self.l1_hit_time = l1_config.hit_time
        self.l2_hit_time = 8.0 + (l2_config.block_size / 16.0)
        self.mem_penalty = 80.0 + (l2_config.block_size / 4.0)
        self.base_cpi = base_cpi
        self.mem_accesses_per_instr = mem_accesses_per_instr

    def access(self, thread_id: int, address: int, is_write: bool = False) -> None:
        """Look up in thread's L1; on miss, look up in shared L2."""
        l1 = self.l1_caches[thread_id]
        if not l1.access(address, is_write=is_write):
            self.l2_cache.access(address, is_write=is_write)

    @property
    def l1_hits(self) -> int:
        return sum(c.hits for c in self.l1_caches)

    @property
    def l1_misses(self) -> int:
        return sum(c.misses for c in self.l1_caches)

    @property
    def l1_hit_rate(self) -> float:
        tot = self.l1_hits + self.l1_misses
        return (self.l1_hits / tot) if tot > 0 else 0.0

    @property
    def l1_miss_rate(self) -> float:
        tot = self.l1_hits + self.l1_misses
        return (self.l1_misses / tot) if tot > 0 else 0.0

    @property
    def amat(self) -> float:
        """AMAT = HitTime(L1) + MissRate(L1) * [HitTime(L2) + MissRate(L2) * MissPenalty(L2)]."""
        l2_time = self.l2_hit_time + self.l2_cache.miss_rate * self.mem_penalty
        return self.l1_hit_time + self.l1_miss_rate * l2_time

    @property
    def cpi(self) -> float:
        """CPI = BaseCPI + (Memory accesses per instruction) * (AMAT - HitTime(L1))."""
        return self.base_cpi + self.mem_accesses_per_instr * max(0.0, self.amat - self.l1_hit_time)
