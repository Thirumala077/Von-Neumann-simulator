"""I/O subsystem: Industrial sensor device, output ports, interrupts, and DMA controller."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from memory import MemorySystem


PORT_WEIGHT = 0
PORT_TEMPERATURE = 1
PORT_QC_OUTPUT = 2
PORT_SENSOR_STATUS = 3

QC_IDLE = 0
QC_ACCEPT = 1
QC_REJECT = 2


@dataclass
class TransferResult:
    """Result of transferring a 16-word sensor buffer via Interrupt I/O or DMA."""

    method: str  # "Interrupt-Driven I/O" or "DMA"
    words_transferred: int
    cpu_instructions: int
    interrupts_raised: int
    dest_address: int
    buffer_data: List[int]
    trace: List[str] = field(default_factory=list)


class SensorDevice:
    """Simulated industrial quality-control sensor (weight & temperature) with IRQ support."""

    def __init__(self, weight: int = 500, temperature: int = 25) -> None:
        self.weight: int = weight
        self.temperature: int = temperature
        self.reading_ready: bool = True
        self.interrupt_pending: bool = False
        self.interrupts_raised: int = 0
        self.interrupts_serviced: int = 0

    def set_readings(self, weight: int, temperature: int) -> None:
        """Update simulated sensor values."""
        self.weight = int(weight)
        self.temperature = int(temperature)

    def raise_interrupt(self) -> None:
        """Signal that a new sensor reading is ready and assert IRQ."""
        self.reading_ready = True
        self.interrupt_pending = True
        self.interrupts_raised += 1

    def acknowledge_interrupt(self) -> None:
        """Clear pending IRQ after CPU services the interrupt."""
        self.interrupt_pending = False
        self.interrupts_serviced += 1

    def reset(self) -> None:
        self.reading_ready = True
        self.interrupt_pending = False
        self.interrupts_raised = 0
        self.interrupts_serviced = 0


class DMAController:
    """Simple DMA controller capable of transferring a 16-word sensor buffer to RAM."""

    def __init__(self) -> None:
        self.busy: bool = False
        self.source_port: int = PORT_WEIGHT
        self.dest_address: int = 224
        self.word_count: int = 16
        self.last_transfer_words: List[int] = []

    def reset(self) -> None:
        self.busy = False
        self.last_transfer_words = []


class IOController:
    """Manages I/O ports, sensor interrupts, QC output port, and DMA vs Interrupt I/O demos."""

    def __init__(self, weight: int = 500, temperature: int = 25) -> None:
        self.sensor = SensorDevice(weight=weight, temperature=temperature)
        self.dma = DMAController()
        self.qc_status: int = QC_IDLE
        self.output_history: List[str] = []
        self.io_log: List[str] = []
        self.last_irq_transfer: TransferResult | None = None
        self.last_dma_transfer: TransferResult | None = None

    def reset(self) -> None:
        """Reset output port, logs, and interrupt state (preserves sensor slider values)."""
        self.sensor.reset()
        self.dma.reset()
        self.qc_status = QC_IDLE
        self.output_history.clear()
        self.io_log.clear()

    def read_port(self, port: int) -> int:
        """Read a value from an I/O port."""
        if port == PORT_WEIGHT:
            val = self.sensor.weight
            self.io_log.append(f"IN Port {port} (Weight Sensor) -> {val}")
            return val
        if port == PORT_TEMPERATURE:
            val = self.sensor.temperature
            self.io_log.append(f"IN Port {port} (Temp Sensor) -> {val}")
            return val
        if port == PORT_QC_OUTPUT:
            return self.qc_status
        if port == PORT_SENSOR_STATUS:
            val = 1 if self.sensor.reading_ready else 0
            self.io_log.append(f"IN Port {port} (Sensor Status) -> {val}")
            return val
        raise ValueError(f"Invalid input port: {port} (valid ports: 0..3)")

    def write_port(self, port: int, value: int) -> None:
        """Write a value to an I/O port."""
        if port == PORT_QC_OUTPUT:
            self.qc_status = value
            if value == QC_ACCEPT:
                label = "ACCEPT"
            elif value == QC_REJECT:
                label = "REJECT"
            else:
                label = f"CODE({value})"
            self.output_history.append(label)
            self.io_log.append(f"OUT Port {port} (QC Actuator) <- {label} ({value})")
            return
        raise ValueError(f"Invalid output port: {port} (valid output port: {PORT_QC_OUTPUT})")

    @property
    def qc_status_label(self) -> str:
        if self.qc_status == QC_ACCEPT:
            return "ACCEPT"
        if self.qc_status == QC_REJECT:
            return "REJECT"
        return "IDLE"

    def _generate_sensor_buffer(self, count: int = 16) -> List[int]:
        """Generate a 16-word buffer of alternating weight & temperature samples."""
        samples: List[int] = []
        for i in range(count):
            if i % 2 == 0:
                # Weight sample around current sensor weight
                samples.append(self.sensor.weight + (i - 4))
            else:
                # Temperature sample around current sensor temperature
                samples.append(self.sensor.temperature + ((i % 5) - 2))
        return samples

    def run_interrupt_driven_transfer(
        self, memory: MemorySystem, dest_addr: int = 224, count: int = 16
    ) -> TransferResult:
        """Simulate transferring a 16-word buffer using Interrupt-Driven I/O.

        For each word:
          1. Sensor raises an interrupt.
          2. CPU executes ISR: IN, STORE [ptr], ADD ptr #1, SUB cnt #1, IRET (5 instructions/word).
        Total CPU instructions = 5 * count (80 for 16 words).
        """
        samples = self._generate_sensor_buffer(count)
        trace: List[str] = []
        instructions_per_word = 5
        total_cpu_instructions = 0

        for idx, sample in enumerate(samples):
            self.sensor.raise_interrupt()
            addr = dest_addr + idx
            # CPU handles ISR for this single word
            memory.write_ram(addr, sample)
            self.sensor.acknowledge_interrupt()
            total_cpu_instructions += instructions_per_word
            trace.append(
                f"Word {idx + 1:02d}/{count}: Sensor IRQ #{idx + 1} -> CPU ISR "
                f"(IN, STORE [{addr}]={sample}, PTR++, CNT--, IRET) -> 5 CPU instrs"
            )

        result = TransferResult(
            method="Interrupt-Driven I/O",
            words_transferred=count,
            cpu_instructions=total_cpu_instructions,
            interrupts_raised=count,
            dest_address=dest_addr,
            buffer_data=samples,
            trace=trace,
        )
        self.last_irq_transfer = result
        self.io_log.append(
            f"Interrupt I/O: transferred {count} words to RAM[{dest_addr}..{dest_addr + count - 1}] "
            f"using {total_cpu_instructions} CPU instructions ({count} IRQs)."
        )
        return result

    def run_dma_transfer(
        self, memory: MemorySystem, dest_addr: int = 224, count: int = 16
    ) -> TransferResult:
        """Simulate transferring a 16-word buffer using DMA.

        CPU executes 4 setup instructions (set port, set dest, set count, start DMA),
        DMA transfers all 16 words directly to RAM without CPU intervention,
        then raises 1 completion interrupt (1 CPU ack instruction).
        Total CPU instructions = 5.
        """
        samples = self._generate_sensor_buffer(count)
        trace: List[str] = [
            f"CPU Setup (4 instrs): OUT DMA_PORT={PORT_WEIGHT}, OUT DMA_DEST={dest_addr}, "
            f"OUT DMA_LEN={count}, OUT DMA_START=1",
        ]
        self.dma.busy = True
        self.dma.dest_address = dest_addr
        self.dma.word_count = count
        self.dma.last_transfer_words = list(samples)

        for idx, sample in enumerate(samples):
            addr = dest_addr + idx
            # DMA writes directly to RAM via bus (bypasses CPU registers & cache)
            memory.write_ram(addr, sample, bypass_cache=True)
            trace.append(f"  DMA Bus Cycle {idx + 1:02d}/{count}: RAM[{addr}] <- {sample} (0 CPU instrs)")

        self.dma.busy = False
        self.sensor.raise_interrupt()
        self.sensor.acknowledge_interrupt()
        trace.append("DMA Done: Raised 1 completion IRQ -> CPU acknowledges (1 instr)")

        total_cpu_instructions = 5
        result = TransferResult(
            method="DMA",
            words_transferred=count,
            cpu_instructions=total_cpu_instructions,
            interrupts_raised=1,
            dest_address=dest_addr,
            buffer_data=samples,
            trace=trace,
        )
        self.last_dma_transfer = result
        self.io_log.append(
            f"DMA Transfer: transferred {count} words to RAM[{dest_addr}..{dest_addr + count - 1}] "
            f"using {total_cpu_instructions} CPU instructions (1 IRQ)."
        )
        return result
