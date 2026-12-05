"""Memory subsystem: 256-word RAM, separate ROM boot region, and 8-line direct-mapped cache."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


RAM_SIZE = 256
ROM_SIZE = 16
CACHE_LINES = 8


@dataclass
class CacheLine:
    """Single line in a direct-mapped cache (1-word block size)."""

    valid: bool = False
    tag: int = 0
    data: int = 0


@dataclass
class MemoryAccessEvent:
    """Record of a single memory access for teaching visibility."""

    step: int
    operation: str  # "READ" or "WRITE"
    region: str  # "RAM" or "ROM"
    address: int
    data: int
    cache_hit: Optional[bool] = None  # None for ROM accesses


class DirectMappedCache:
    """8-line direct-mapped cache with configurable hit time and miss penalty."""

    def __init__(self, num_lines: int = CACHE_LINES, hit_time: float = 1.0, miss_penalty: float = 10.0) -> None:
        self.num_lines = num_lines
        self.hit_time = hit_time
        self.miss_penalty = miss_penalty
        self.lines: List[CacheLine] = [CacheLine() for _ in range(num_lines)]
        self.hits: int = 0
        self.misses: int = 0

    def reset(self) -> None:
        """Clear all cache lines and reset hit/miss counters."""
        self.lines = [CacheLine() for _ in range(self.num_lines)]
        self.hits = 0
        self.misses = 0

    def configure(self, hit_time: float, miss_penalty: float) -> None:
        """Update timing parameters (must be non-negative)."""
        if hit_time < 0 or miss_penalty < 0:
            raise ValueError("Hit time and miss penalty must be non-negative.")
        self.hit_time = float(hit_time)
        self.miss_penalty = float(miss_penalty)

    def _index_and_tag(self, address: int) -> tuple[int, int]:
        index = address % self.num_lines
        tag = address // self.num_lines
        return index, tag

    def read(self, address: int, ram: List[int]) -> tuple[int, bool]:
        """Read a word through the cache. Returns (data, is_hit)."""
        index, tag = self._index_and_tag(address)
        line = self.lines[index]
        if line.valid and line.tag == tag:
            self.hits += 1
            return line.data, True

        # Cache miss: fetch word from RAM into the mapped cache line
        self.misses += 1
        data = ram[address]
        line.valid = True
        line.tag = tag
        line.data = data
        return data, False

    def write(self, address: int, value: int, ram: List[int]) -> bool:
        """Write-through with write-allocate. Returns whether it was a cache hit."""
        index, tag = self._index_and_tag(address)
        line = self.lines[index]
        is_hit = line.valid and line.tag == tag
        if is_hit:
            self.hits += 1
        else:
            self.misses += 1

        # Write-through to RAM and update cache line
        ram[address] = value
        line.valid = True
        line.tag = tag
        line.data = value
        return is_hit

    @property
    def total_accesses(self) -> int:
        return self.hits + self.misses

    @property
    def hit_rate(self) -> float:
        total = self.total_accesses
        return (self.hits / total) if total > 0 else 0.0

    @property
    def miss_rate(self) -> float:
        total = self.total_accesses
        return (self.misses / total) if total > 0 else 0.0

    @property
    def average_memory_access_time(self) -> float:
        """AMAT = hit_time + miss_rate * miss_penalty."""
        return self.hit_time + self.miss_rate * self.miss_penalty


class MemorySystem:
    """Combines 256-word RAM, 16-word ROM boot region, and direct-mapped cache."""

    def __init__(self, hit_time: float = 1.0, miss_penalty: float = 10.0) -> None:
        self.ram: List[int] = [0] * RAM_SIZE
        # Pre-populated ROM boot code (e.g., boot status/vector metadata)
        self.rom: List[int] = self._default_rom()
        self.cache = DirectMappedCache(CACHE_LINES, hit_time=hit_time, miss_penalty=miss_penalty)
        self.access_log: List[MemoryAccessEvent] = []
        self._access_step: int = 0

    @staticmethod
    def _default_rom() -> List[int]:
        """Create default read-only boot ROM contents."""
        rom = [0] * ROM_SIZE
        # Boot header / reset vector / hardware constants
        rom[0] = 0xB007  # Boot signature
        rom[1] = 0x0000  # Reset entry point in RAM (0x00)
        rom[2] = 0x00E0  # Default DMA buffer base address (224)
        rom[3] = 0x0010  # Default DMA buffer length (16 words)
        rom[4] = 0x0001  # Boot self-test OK flag
        return rom

    def reset_ram_and_cache(self) -> None:
        """Clear RAM, cache, and access log while preserving ROM."""
        self.ram = [0] * RAM_SIZE
        self.cache.reset()
        self.access_log.clear()
        self._access_step = 0

    def clear_cache_and_log(self) -> None:
        """Reset cache stats and access log without wiping loaded program in RAM."""
        self.cache.reset()
        self.access_log.clear()
        self._access_step = 0

    def _validate_ram_addr(self, address: int) -> None:
        if not isinstance(address, int) or not (0 <= address < RAM_SIZE):
            raise ValueError(f"RAM address out of range: {address} (valid 0..{RAM_SIZE - 1})")

    def _validate_rom_addr(self, address: int) -> None:
        if not isinstance(address, int) or not (0 <= address < ROM_SIZE):
            raise ValueError(f"ROM address out of range: {address} (valid 0..{ROM_SIZE - 1})")

    def read_ram(self, address: int, bypass_cache: bool = False) -> int:
        """Read a word from RAM (through cache by default) and log the access."""
        self._validate_ram_addr(address)
        self._access_step += 1
        if bypass_cache:
            data = self.ram[address]
            self.access_log.append(
                MemoryAccessEvent(
                    step=self._access_step,
                    operation="READ",
                    region="RAM",
                    address=address,
                    data=data,
                    cache_hit=None,
                )
            )
            return data

        data, is_hit = self.cache.read(address, self.ram)
        self.access_log.append(
            MemoryAccessEvent(
                step=self._access_step,
                operation="READ",
                region="RAM",
                address=address,
                data=data,
                cache_hit=is_hit,
            )
        )
        return data

    def write_ram(self, address: int, value: int, bypass_cache: bool = False) -> None:
        """Write a word to RAM (through cache by default) and log the access."""
        self._validate_ram_addr(address)
        self._access_step += 1
        if bypass_cache:
            self.ram[address] = value
            self.access_log.append(
                MemoryAccessEvent(
                    step=self._access_step,
                    operation="WRITE",
                    region="RAM",
                    address=address,
                    data=value,
                    cache_hit=None,
                )
            )
            return

        is_hit = self.cache.write(address, value, self.ram)
        self.access_log.append(
            MemoryAccessEvent(
                step=self._access_step,
                operation="WRITE",
                region="RAM",
                address=address,
                data=value,
                cache_hit=is_hit,
            )
        )

    def read_rom(self, address: int) -> int:
        """Read a word from the read-only boot ROM."""
        self._validate_rom_addr(address)
        self._access_step += 1
        data = self.rom[address]
        self.access_log.append(
            MemoryAccessEvent(
                step=self._access_step,
                operation="READ",
                region="ROM",
                address=address,
                data=data,
                cache_hit=None,
            )
        )
        return data

    def load_program(self, words: dict[int, int]) -> None:
        """Load assembled machine words into RAM without polluting cache stats."""
        self.reset_ram_and_cache()
        for addr, word in words.items():
            self._validate_ram_addr(addr)
            self.ram[addr] = word
