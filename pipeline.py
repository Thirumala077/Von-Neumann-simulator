"""4-stage instruction pipeline simulator (IF, ID, EX, WB) and speedup calculator."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from cpu import ExecutionRecord


STAGES = ("IF", "ID", "EX", "WB")


@dataclass
class PipelineRow:
    """One instruction's timeline across pipeline cycles."""

    step: int
    instruction: str
    start_cycle: int
    stages: Dict[int, str]  # cycle_number (1-based) -> "IF" | "ID" | "EX" | "WB" | "STALL"


@dataclass
class PipelineResult:
    """Summary and cycle-by-cycle table of a 4-stage pipeline simulation."""

    rows: List[PipelineRow]
    total_cycles: int
    non_pipelined_cycles: int
    speedup: float
    stall_cycles: int


def simulate_pipeline(records: List[ExecutionRecord]) -> PipelineResult:
    """Simulate a 4-stage (IF, ID, EX, WB) pipeline for the given executed instructions.

    Models:
      - In-order 1-instruction-per-cycle issue when no hazards exist.
      - Control hazard: a taken branch flushes/stalls the next instruction's IF by 2 cycles
        (branch target resolved at EX).
      - Data hazard (RAW): if instruction i-1 writes a register that instruction i reads,
        instruction i stalls 1 cycle at ID before entering EX (assuming no full forwarding).
    """
    if not records:
        return PipelineResult(
            rows=[],
            total_cycles=0,
            non_pipelined_cycles=0,
            speedup=0.0,
            stall_cycles=0,
        )

    rows: List[PipelineRow] = []
    stall_cycles = 0
    prev_if_cycle = 0
    prev_ex_cycle = 0
    prev_dest: Optional[str] = None
    prev_branch_taken = False
    max_cycle = 0

    for rec in records:
        # Earliest cycle this instruction can enter IF
        if_cycle = prev_if_cycle + 1
        if prev_branch_taken:
            # Control hazard: wait until branch target is resolved in EX
            branch_stall = max(0, (prev_ex_cycle + 1) - if_cycle)
            stall_cycles += branch_stall
            if_cycle += branch_stall

        id_cycle = if_cycle + 1

        # Data hazard (RAW) against immediately preceding instruction
        data_stall = 0
        if prev_dest is not None and prev_dest in rec.src_regs:
            # Wait 1 cycle so previous instruction reaches WB before this enters EX
            data_stall = 1
            stall_cycles += data_stall

        stages: Dict[int, str] = {if_cycle: "IF", id_cycle: "ID"}
        if data_stall:
            stages[id_cycle + 1] = "STALL"
        ex_cycle = id_cycle + 1 + data_stall
        wb_cycle = ex_cycle + 1
        stages[ex_cycle] = "EX"
        stages[wb_cycle] = "WB"

        max_cycle = max(max_cycle, wb_cycle)
        rows.append(
            PipelineRow(
                step=rec.step,
                instruction=f"[{rec.pc:03d}] {rec.text}",
                start_cycle=if_cycle,
                stages=stages,
            )
        )

        prev_if_cycle = if_cycle
        prev_ex_cycle = ex_cycle
        prev_dest = rec.dest_reg
        prev_branch_taken = rec.branch_taken

    non_pipelined_cycles = len(records) * 4
    speedup = (non_pipelined_cycles / max_cycle) if max_cycle > 0 else 0.0

    return PipelineResult(
        rows=rows,
        total_cycles=max_cycle,
        non_pipelined_cycles=non_pipelined_cycles,
        speedup=speedup,
        stall_cycles=stall_cycles,
    )
