"""Synthetic Indian Rail ticketing workload generator (normal & peak windows)."""

from __future__ import annotations

from dataclasses import dataclass
import random
from typing import List, Tuple


# Each memory access is (thread_id, address_32bit, is_write)
TraceEntry = Tuple[int, int, bool]


@dataclass
class WorkloadConfig:
    """Configuration parameters for synthetic booking trace generation."""

    mode: str = "peak"  # "normal" or "peak"
    trace_length: int = 200_000
    num_trains: int = 2_000
    hot_train_fraction: float = 0.10
    hot_train_share: float = 0.72  # ~71.9% of seat-map requests hit top 10% trains
    pnr_repeat_prob: float = 0.25
    write_ratio: float = 0.20
    num_threads: int = 1
    seed: int = 42


class WorkloadGenerator:
    """Generates reproducible 32-bit address traces for Indian Rail ticketing servers."""

    def __init__(self, config: WorkloadConfig) -> None:
        if config.mode not in ("normal", "peak"):
            raise ValueError("Workload mode must be 'normal' or 'peak'.")
        if config.trace_length <= 0:
            raise ValueError("Trace length must be positive.")
        if config.num_threads <= 0:
            raise ValueError("Number of threads must be positive.")
        self.config = config

    def generate(self) -> List[TraceEntry]:
        """Generate interleaved (thread_id, 32-bit address, is_write) trace."""
        rng = random.Random(self.config.seed)
        cfg = self.config

        hot_count = max(1, int(cfg.num_trains * cfg.hot_train_fraction))
        hot_share = cfg.hot_train_share if cfg.mode == "peak" else 0.25
        pnr_prob = cfg.pnr_repeat_prob if cfg.mode == "peak" else 0.10

        # Base virtual address regions (within 32-bit space, 256 KB working set)
        seat_map_base = 0x0001_0000
        pnr_base = 0x0008_0000
        fare_base = 0x000F_0000

        recent_pnrs: List[int] = [pnr_base + i * 64 for i in range(64)]
        trace: List[TraceEntry] = []

        # Generate per-thread streams and interleave in round-robin order
        per_thread = cfg.trace_length // cfg.num_threads
        remainder = cfg.trace_length % cfg.num_threads

        thread_streams: List[List[TraceEntry]] = []
        for tid in range(cfg.num_threads):
            count = per_thread + (1 if tid < remainder else 0)
            stream: List[TraceEntry] = []
            seq_left = 0
            seq_addr = seat_map_base

            for _ in range(count):
                is_write = rng.random() < cfg.write_ratio

                if seq_left > 0:
                    # Spatial locality: consecutive seat-map entries (32-byte strides)
                    addr = seq_addr
                    seq_addr += 32
                    seq_left -= 1
                elif rng.random() < pnr_prob:
                    # Temporal locality: repeated PNR enquiry
                    addr = rng.choice(recent_pnrs)
                elif rng.random() < 0.15:
                    # Fare table lookup
                    train_id = rng.randrange(hot_count if rng.random() < hot_share else cfg.num_trains)
                    addr = fare_base + (train_id % 256) * 32
                else:
                    # Seat-map access (Zipf-like skew: most requests hit top hot trains)
                    if rng.random() < hot_share:
                        train_id = int(hot_count * (rng.random() ** 3.5))
                    else:
                        train_id = rng.randrange(cfg.num_trains)
                    addr = seat_map_base + train_id * 128
                    # Start a short sequential burst for spatial locality
                    seq_left = 3
                    seq_addr = addr + 32

                    # Occasionally update recent PNR pool (compact hot PNR working set)
                    if rng.random() < 0.20:
                        pnr_addr = pnr_base + int(128 * (rng.random() ** 2.5)) * 64
                        recent_pnrs[rng.randrange(len(recent_pnrs))] = pnr_addr

                stream.append((tid, addr & 0xFFFF_FFFF, is_write))
            thread_streams.append(stream)

        # Round-robin interleaving across threads
        max_len = max((len(s) for s in thread_streams), default=0)
        for i in range(max_len):
            for tid in range(cfg.num_threads):
                if i < len(thread_streams[tid]):
                    trace.append(thread_streams[tid][i])

        return trace
