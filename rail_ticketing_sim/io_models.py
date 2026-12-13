"""I/O Interfacing Models: Programmed I/O, Interrupt-Driven I/O, and DMA."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List


@dataclass
class IOComparisonRow:
    """CPU and bus cycle metrics for one I/O transfer technique."""

    technique: str
    block_words: int
    total_transfer_cycles: int
    cpu_cycles_consumed: int
    cpu_saved_pct: float
    description: str


def compare_io_techniques(
    block_words: int = 1024,  # 4 KB block (1024 32-bit words)
    device_cycles_per_word: int = 100,
    isr_cycles_per_word: int = 44,
    dma_setup_and_done_cycles: int = 300,
    dma_bus_cycles_per_word: int = 1,
) -> List[IOComparisonRow]:
    """Compare CPU cycles consumed by Programmed I/O, Interrupt I/O, and DMA."""
    if block_words <= 0:
        raise ValueError("Block word count must be positive.")

    # 1. Programmed I/O: CPU polls status and moves every word
    pio_total = block_words * device_cycles_per_word
    pio_cpu = pio_total

    # 2. Interrupt-driven I/O: CPU free between words, runs ISR for each word
    irq_total = block_words * device_cycles_per_word
    irq_cpu = block_words * isr_cycles_per_word

    # 3. DMA (cycle-stealing): CPU pays setup + 1 completion IRQ + 1 stolen bus cycle/word
    dma_total = dma_setup_and_done_cycles + block_words * device_cycles_per_word
    dma_cpu_cycle_steal = dma_setup_and_done_cycles + block_words * dma_bus_cycles_per_word

    # 4. DMA (burst): CPU pays only setup + 1 completion IRQ
    dma_cpu_burst = dma_setup_and_done_cycles

    return [
        IOComparisonRow(
            technique="Programmed I/O",
            block_words=block_words,
            total_transfer_cycles=pio_total,
            cpu_cycles_consumed=pio_cpu,
            cpu_saved_pct=0.0,
            description="CPU polls status and moves every word",
        ),
        IOComparisonRow(
            technique="Interrupt-driven I/O",
            block_words=block_words,
            total_transfer_cycles=irq_total,
            cpu_cycles_consumed=irq_cpu,
            cpu_saved_pct=(1.0 - irq_cpu / pio_cpu) * 100.0,
            description="CPU runs ISR per word; free between interrupts",
        ),
        IOComparisonRow(
            technique="DMA (Cycle-Stealing)",
            block_words=block_words,
            total_transfer_cycles=dma_total,
            cpu_cycles_consumed=dma_cpu_cycle_steal,
            cpu_saved_pct=(1.0 - dma_cpu_cycle_steal / pio_cpu) * 100.0,
            description="Setup + 1 completion IRQ + 1 bus cycle/word",
        ),
        IOComparisonRow(
            technique="DMA (Burst Mode)",
            block_words=block_words,
            total_transfer_cycles=dma_total,
            cpu_cycles_consumed=dma_cpu_burst,
            cpu_saved_pct=(1.0 - dma_cpu_burst / pio_cpu) * 100.0,
            description="Setup + 1 completion IRQ only",
        ),
    ]
