"""Simulated Von Neumann CPU: registers, ALU, flags, and fetch-decode-execute control unit."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from assembler import (
    MODE_DIRECT,
    MODE_IMMEDIATE,
    MODE_IMPLIED,
    MODE_REGISTER,
    MODE_REG_INDIRECT,
    OP_ADD,
    OP_AND,
    OP_CMP,
    OP_HALT,
    OP_IN,
    OP_JEQ,
    OP_JGT,
    OP_JLT,
    OP_JMP,
    OP_LOAD,
    OP_OR,
    OP_OUT,
    OP_STORE,
    OP_SUB,
    REG_MAP,
    REG_NAME_BY_ID,
    DecodedInstruction,
    decode_instruction,
)
from io_devices import IOController
from memory import MemorySystem


@dataclass
class Flags:
    """Processor status flags."""

    zero: bool = False
    negative: bool = False
    carry: bool = False


@dataclass
class ExecutionRecord:
    """Metadata for a single executed instruction (used by trace log and pipeline view)."""

    step: int
    pc: int
    mnemonic: str
    text: str
    dest_reg: Optional[str]
    src_regs: List[str]
    branch_taken: bool
    cycles: int
    stage_notes: str


class ALU:
    """Arithmetic Logic Unit supporting ADD, SUB, AND, OR, and CMP."""

    @staticmethod
    def execute(op: str, a: int, b: int, flags: Flags) -> int:
        """Perform an ALU operation on two integers and update Z, N, C flags."""
        if op == "ADD":
            result = a + b
            # 32-bit unsigned carry / overflow check
            flags.carry = ((a & 0xFFFFFFFF) + (b & 0xFFFFFFFF)) > 0xFFFFFFFF
        elif op == "SUB":
            result = a - b
            flags.carry = a < b  # Borrow flag
        elif op == "CMP":
            result = a - b
            flags.carry = a < b
        elif op == "AND":
            result = a & b
            flags.carry = False
        elif op == "OR":
            result = a | b
            flags.carry = False
        else:
            raise ValueError(f"Unsupported ALU operation: {op}")

        flags.zero = result == 0
        flags.negative = result < 0
        return result


class CPU:
    """Von Neumann CPU with PC, IR, MAR, MBR, AC, R0-R3, ALU, and Control Unit."""

    def __init__(self, memory: MemorySystem, io: IOController) -> None:
        self.memory = memory
        self.io = io

        # Special-purpose registers
        self.pc: int = 0
        self.ir: int = 0
        self.mar: int = 0
        self.mbr: int = 0
        self.ac: int = 0

        # 4 general-purpose registers (R0..R3)
        self.gpr: List[int] = [0, 0, 0, 0]

        self.flags = Flags()
        self.alu = ALU()

        self.halted: bool = False
        self.interrupt_enabled: bool = True
        self.instruction_count: int = 0
        self.total_cycles: int = 0
        self.clock_speed_mhz: float = 10.0

        self.last_decoded: Optional[DecodedInstruction] = None
        self.execution_history: List[ExecutionRecord] = []
        self.cycle_log: List[str] = []

    def reset(self, clear_memory: bool = False) -> None:
        """Reset CPU registers, flags, counters, and optionally RAM."""
        self.pc = 0
        self.ir = 0
        self.mar = 0
        self.mbr = 0
        self.ac = 0
        self.gpr = [0, 0, 0, 0]
        self.flags = Flags()
        self.halted = False
        self.instruction_count = 0
        self.total_cycles = 0
        self.last_decoded = None
        self.execution_history.clear()
        self.cycle_log.clear()
        self.io.reset()
        if clear_memory:
            self.memory.reset_ram_and_cache()
        else:
            self.memory.clear_cache_and_log()

    def get_register(self, reg_id: int) -> int:
        if reg_id == REG_MAP["AC"]:
            return self.ac
        if 0 <= reg_id < 4:
            return self.gpr[reg_id]
        raise ValueError(f"Invalid register ID: {reg_id}")

    def set_register(self, reg_id: int, value: int) -> None:
        if reg_id == REG_MAP["AC"]:
            self.ac = value
        elif 0 <= reg_id < 4:
            self.gpr[reg_id] = value
        else:
            raise ValueError(f"Invalid register ID: {reg_id}")

    def step(self) -> Optional[ExecutionRecord]:
        """Run one complete Fetch -> Decode -> Execute -> Interrupt-Check cycle.

        Returns the ExecutionRecord for this instruction, or None if already halted.
        """
        if self.halted:
            return None

        current_pc = self.pc

        # =====================================================================
        # STAGE 1: FETCH
        # Place PC into MAR, read instruction word from memory into MBR,
        # transfer MBR into IR, and increment PC to point to next instruction.
        # =====================================================================
        self.mar = current_pc
        self.mbr = self.memory.read_ram(self.mar)
        self.ir = self.mbr
        self.pc = current_pc + 1
        fetch_note = f"IF: MAR<-{self.mar}, MBR<-RAM[{self.mar}], IR<-0x{self.ir:08X}, PC<-{self.pc}"

        # =====================================================================
        # STAGE 2: DECODE
        # Control Unit decodes IR into opcode, target register, addressing mode,
        # and operand.
        # =====================================================================
        decoded = decode_instruction(self.ir)
        self.last_decoded = decoded
        instr_text = decoded.format_text()
        decode_note = f"ID: {instr_text}"

        # Track register dependencies for pipeline hazard analysis
        dest_reg: Optional[str] = None
        src_regs: List[str] = []
        reg_name = REG_NAME_BY_ID.get(decoded.reg, "AC")

        if decoded.mode in (MODE_REGISTER, MODE_REG_INDIRECT):
            src_regs.append(REG_NAME_BY_ID.get(decoded.operand, "AC"))

        if decoded.opcode in (OP_ADD, OP_SUB, OP_AND, OP_OR, OP_CMP, OP_STORE, OP_OUT):
            if reg_name not in src_regs:
                src_regs.append(reg_name)

        if decoded.opcode in (OP_LOAD, OP_ADD, OP_SUB, OP_AND, OP_OR, OP_IN):
            dest_reg = reg_name

        # =====================================================================
        # STAGE 3: EXECUTE (+ Memory / Writeback)
        # Resolve effective operand, perform ALU or I/O or control-flow action.
        # =====================================================================
        branch_taken = False
        instr_cycles = 4  # Base 4 cycles (IF, ID, EX, WB)
        exec_note = ""

        op = decoded.opcode

        if op == OP_HALT:
            self.halted = True
            exec_note = "EX: HALT asserted; CPU stopped."

        elif op == OP_LOAD:
            val, mem_cycles = self._read_operand(decoded)
            instr_cycles += mem_cycles
            self.set_register(decoded.reg, val)
            exec_note = f"EX/WB: {reg_name} <- {val}"

        elif op == OP_STORE:
            val = self.get_register(decoded.reg)
            mem_cycles = self._write_operand(decoded, val)
            instr_cycles += mem_cycles
            exec_note = f"EX/MEM: Stored {reg_name} ({val})"

        elif op in (OP_ADD, OP_SUB, OP_AND, OP_OR, OP_CMP):
            a = self.get_register(decoded.reg)
            b, mem_cycles = self._read_operand(decoded)
            instr_cycles += mem_cycles
            alu_op = decoded.mnemonic
            res = self.alu.execute(alu_op, a, b, self.flags)
            if op != OP_CMP:
                self.set_register(decoded.reg, res)
                exec_note = f"EX/WB: {reg_name} <- {a} {alu_op} {b} = {res} (Z={int(self.flags.zero)} N={int(self.flags.negative)} C={int(self.flags.carry)})"
            else:
                exec_note = f"EX: CMP {a}, {b} -> Z={int(self.flags.zero)} N={int(self.flags.negative)} C={int(self.flags.carry)}"

        elif op == OP_JMP:
            self.pc = decoded.operand
            branch_taken = True
            exec_note = f"EX: JMP -> PC <- {self.pc}"

        elif op == OP_JLT:
            if self.flags.negative:
                self.pc = decoded.operand
                branch_taken = True
                exec_note = f"EX: JLT taken -> PC <- {self.pc}"
            else:
                exec_note = "EX: JLT not taken"

        elif op == OP_JGT:
            if not self.flags.zero and not self.flags.negative:
                self.pc = decoded.operand
                branch_taken = True
                exec_note = f"EX: JGT taken -> PC <- {self.pc}"
            else:
                exec_note = "EX: JGT not taken"

        elif op == OP_JEQ:
            if self.flags.zero:
                self.pc = decoded.operand
                branch_taken = True
                exec_note = f"EX: JEQ taken -> PC <- {self.pc}"
            else:
                exec_note = "EX: JEQ not taken"

        elif op == OP_IN:
            val = self.io.read_port(decoded.operand)
            self.set_register(decoded.reg, val)
            instr_cycles += 1
            exec_note = f"EX/WB: {reg_name} <- IN(port {decoded.operand}) = {val}"

        elif op == OP_OUT:
            val = self.get_register(decoded.reg)
            self.io.write_port(decoded.operand, val)
            instr_cycles += 1
            exec_note = f"EX: OUT(port {decoded.operand}) <- {reg_name} ({val})"

        else:
            self.halted = True
            raise RuntimeError(f"Unknown opcode {op} at PC={current_pc}")

        # =====================================================================
        # STAGE 4: INTERRUPT CHECK
        # If an external sensor interrupt is pending and interrupts are enabled,
        # acknowledge the IRQ and record the interrupt service event.
        # =====================================================================
        irq_note = ""
        if self.interrupt_enabled and self.io.sensor.interrupt_pending and not self.halted:
            self.io.sensor.acknowledge_interrupt()
            instr_cycles += 2
            irq_note = " | IRQ: Serviced sensor interrupt"

        self.instruction_count += 1
        self.total_cycles += instr_cycles

        stage_notes = f"{fetch_note} | {decode_note} | {exec_note}{irq_note}"
        self.cycle_log.append(f"[{self.instruction_count:03d}] PC={current_pc:03d}: {instr_text}  ->  {exec_note}{irq_note}")

        record = ExecutionRecord(
            step=self.instruction_count,
            pc=current_pc,
            mnemonic=decoded.mnemonic,
            text=instr_text,
            dest_reg=dest_reg,
            src_regs=src_regs,
            branch_taken=branch_taken,
            cycles=instr_cycles,
            stage_notes=stage_notes,
        )
        self.execution_history.append(record)
        return record

    def _read_operand(self, decoded: DecodedInstruction) -> tuple[int, int]:
        """Resolve an operand value according to its addressing mode. Returns (value, extra_cycles)."""
        if decoded.mode == MODE_IMMEDIATE:
            return decoded.operand, 0
        if decoded.mode == MODE_REGISTER:
            return self.get_register(decoded.operand), 0
        if decoded.mode == MODE_DIRECT:
            self.mar = decoded.operand
            self.mbr = self.memory.read_ram(self.mar)
            return self.mbr, 1
        if decoded.mode == MODE_REG_INDIRECT:
            addr = self.get_register(decoded.operand)
            self.mar = addr
            self.mbr = self.memory.read_ram(self.mar)
            return self.mbr, 1
        raise ValueError(f"Unsupported read addressing mode: {decoded.mode}")

    def _write_operand(self, decoded: DecodedInstruction, value: int) -> int:
        """Write a value to the target specified by addressing mode. Returns extra_cycles."""
        if decoded.mode == MODE_REGISTER:
            self.set_register(decoded.operand, value)
            return 0
        if decoded.mode == MODE_DIRECT:
            self.mar = decoded.operand
            self.mbr = value
            self.memory.write_ram(self.mar, self.mbr)
            return 1
        if decoded.mode == MODE_REG_INDIRECT:
            addr = self.get_register(decoded.operand)
            self.mar = addr
            self.mbr = value
            self.memory.write_ram(self.mar, self.mbr)
            return 1
        raise ValueError(f"Unsupported write addressing mode: {decoded.mode}")

    @property
    def cpi(self) -> float:
        """Cycles Per Instruction."""
        return (self.total_cycles / self.instruction_count) if self.instruction_count > 0 else 0.0

    @property
    def mips(self) -> float:
        """Million Instructions Per Second at configured clock_speed_mhz."""
        if self.cpi <= 0:
            return 0.0
        return self.clock_speed_mhz / self.cpi
