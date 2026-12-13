"""Virtual Memory Unit: Paging, Page Table, TLB (LRU), and Page Replacement (FIFO/LRU)."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import math
from typing import Dict


class InvalidVirtualAddressError(ValueError):
    """Raised when an address lies outside the configured 32-bit virtual address space."""


@dataclass
class VMConfig:
    """Configuration for the virtual memory subsystem."""

    page_size_bytes: int = 4096
    num_frames: int = 64
    tlb_entries: int = 16
    page_replacement: str = "LRU"  # "FIFO" or "LRU"
    t_tlb: float = 1.0
    t_mem: float = 96.0
    t_fault: float = 10_000.0

    def validate(self) -> None:
        if self.page_size_bytes <= 0 or (self.page_size_bytes & (self.page_size_bytes - 1)) != 0:
            raise ValueError("Page size must be a positive power of two.")
        if self.num_frames <= 0:
            raise ValueError("Number of physical frames must be positive.")
        if self.tlb_entries <= 0:
            raise ValueError("TLB entries must be positive.")
        if self.page_replacement.upper() not in ("FIFO", "LRU"):
            raise ValueError("Page replacement must be FIFO or LRU.")


class VirtualMemoryUnit:
    """Translates 32-bit virtual addresses to physical addresses via TLB and Page Table."""

    def __init__(self, config: VMConfig) -> None:
        config.validate()
        self.config = config
        self.offset_bits = int(math.log2(config.page_size_bytes))
        self.policy = config.page_replacement.upper()

        # Fully-associative LRU TLB: VPN -> frame
        self.tlb: OrderedDict[int, int] = OrderedDict()
        # Resident pages: VPN -> frame (ordered for FIFO/LRU eviction)
        self.page_table: OrderedDict[int, int] = OrderedDict()
        self.free_frames = list(range(config.num_frames))

        self.tlb_hits = 0
        self.tlb_misses = 0
        self.page_faults = 0
        self.invalid_accesses = 0
        self.total_accesses = 0

    def translate(self, virtual_address: int) -> int:
        """Translate a 32-bit virtual address to a physical address."""
        if not (0 <= virtual_address <= 0xFFFF_FFFF):
            self.invalid_accesses += 1
            raise InvalidVirtualAddressError(
                f"Virtual address 0x{virtual_address:X} is outside 32-bit address space."
            )

        self.total_accesses += 1
        offset = virtual_address & ((1 << self.offset_bits) - 1)
        vpn = virtual_address >> self.offset_bits

        # 1. Check TLB
        if vpn in self.tlb:
            self.tlb_hits += 1
            self.tlb.move_to_end(vpn)
            frame = self.tlb[vpn]
            if self.policy == "LRU" and vpn in self.page_table:
                self.page_table.move_to_end(vpn)
            return (frame << self.offset_bits) | offset

        self.tlb_misses += 1

        # 2. Walk Page Table
        if vpn in self.page_table:
            frame = self.page_table[vpn]
            if self.policy == "LRU":
                self.page_table.move_to_end(vpn)
        else:
            # 3. Page Fault -> allocate or evict victim frame
            self.page_faults += 1
            if self.free_frames:
                frame = self.free_frames.pop(0)
            else:
                victim_vpn, frame = self.page_table.popitem(last=False)
                self.tlb.pop(victim_vpn, None)
            self.page_table[vpn] = frame

        # Insert into TLB (LRU eviction if full)
        if len(self.tlb) >= self.config.tlb_entries:
            self.tlb.popitem(last=False)
        self.tlb[vpn] = frame
        return (frame << self.offset_bits) | offset

    @property
    def tlb_hit_rate(self) -> float:
        total = self.tlb_hits + self.tlb_misses
        return (self.tlb_hits / total) if total > 0 else 0.0

    @property
    def page_fault_rate(self) -> float:
        return (self.page_faults / self.total_accesses) if self.total_accesses > 0 else 0.0

    @property
    def effective_access_time(self) -> float:
        """EAT = (1-p)*[h*(tTLB + tMEM) + (1-h)*(tTLB + 2*tMEM)] + p*tFAULT."""
        h = self.tlb_hit_rate
        p = self.page_fault_rate
        c = self.config
        no_fault_time = h * (c.t_tlb + c.t_mem) + (1.0 - h) * (c.t_tlb + 2.0 * c.t_mem)
        return (1.0 - p) * no_fault_time + p * c.t_fault
