"""Two-pass assembler and instruction encoding for the Von Neumann processor."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from memory import RAM_SIZE


# Opcodes
OP_HALT = 0
OP_LOAD = 1
OP_STORE = 2
OP_ADD = 3
OP_SUB = 4
OP_AND = 5
OP_OR = 6
OP_CMP = 7
OP_JMP = 8
OP_JLT = 9
OP_JGT = 10
OP_JEQ = 11
OP_IN = 12
OP_OUT = 13

OPCODE_NAMES: Dict[str, int] = {
    "HALT": OP_HALT,
    "LOAD": OP_LOAD,
    "STORE": OP_STORE,
    "ADD": OP_ADD,
    "SUB": OP_SUB,
    "AND": OP_AND,
    "OR": OP_OR,
    "CMP": OP_CMP,
    "JMP": OP_JMP,
    "JLT": OP_JLT,
    "JGT": OP_JGT,
    "JEQ": OP_JEQ,
    "IN": OP_IN,
    "OUT": OP_OUT,
}

OPCODE_BY_ID: Dict[int, str] = {v: k for k, v in OPCODE_NAMES.items()}

# Addressing modes
MODE_IMPLIED = 0
MODE_IMMEDIATE = 1
MODE_DIRECT = 2
MODE_REGISTER = 3
MODE_REG_INDIRECT = 4

# Register IDs
REG_MAP: Dict[str, int] = {
    "R0": 0,
    "R1": 1,
    "R2": 2,
    "R3": 3,
    "AC": 15,
}
REG_NAME_BY_ID: Dict[int, str] = {v: k for k, v in REG_MAP.items()}


class AssemblerError(Exception):
    """Raised when assembly source contains an error, with 1-based line number."""

    def __init__(self, message: str, line_number: int) -> None:
        self.message = message
        self.line_number = line_number
        super().__init__(f"Line {line_number}: {message}")


@dataclass
class DecodedInstruction:
    """Decoded fields extracted from a 32-bit instruction word."""

    opcode: int
    mnemonic: str
    reg: int
    mode: int
    operand: int

    def format_text(self) -> str:
        """Return a human-readable disassembly string."""
        if self.opcode == OP_HALT:
            return "HALT"
        reg_name = REG_NAME_BY_ID.get(self.reg, "AC")
        if self.opcode in (OP_JMP, OP_JLT, OP_JGT, OP_JEQ):
            return f"{self.mnemonic} {self.operand}"
        if self.opcode in (OP_IN, OP_OUT):
            if self.reg != REG_MAP["AC"]:
                return f"{self.mnemonic} {reg_name}, {self.operand}"
            return f"{self.mnemonic} {self.operand}"

        if self.mode == MODE_IMMEDIATE:
            op_str = f"#{self.operand}"
        elif self.mode == MODE_DIRECT:
            op_str = f"[{self.operand}]"
        elif self.mode == MODE_REGISTER:
            op_str = REG_NAME_BY_ID.get(self.operand, f"R{self.operand}")
        elif self.mode == MODE_REG_INDIRECT:
            op_str = f"[{REG_NAME_BY_ID.get(self.operand, f'R{self.operand}')}]"
        else:
            op_str = str(self.operand)

        if self.reg != REG_MAP["AC"]:
            return f"{self.mnemonic} {reg_name}, {op_str}"
        return f"{self.mnemonic} {op_str}"


def encode_instruction(opcode: int, reg: int, mode: int, operand: int) -> int:
    """Pack opcode, register, addressing mode, and 16-bit operand into a 32-bit word."""
    operand_16 = operand & 0xFFFF
    return ((opcode & 0xFF) << 24) | ((reg & 0xF) << 20) | ((mode & 0xF) << 16) | operand_16


def decode_instruction(word: int) -> DecodedInstruction:
    """Unpack a 32-bit integer word into a DecodedInstruction."""
    opcode = (word >> 24) & 0xFF
    reg = (word >> 20) & 0xF
    mode = (word >> 16) & 0xF
    raw_operand = word & 0xFFFF
    # Sign-extend 16-bit immediate values
    if mode == MODE_IMMEDIATE and (raw_operand & 0x8000):
        operand = raw_operand - 0x10000
    else:
        operand = raw_operand
    mnemonic = OPCODE_BY_ID.get(opcode, f"UNKNOWN({opcode})")
    return DecodedInstruction(
        opcode=opcode,
        mnemonic=mnemonic,
        reg=reg,
        mode=mode,
        operand=operand,
    )


@dataclass
class AssemblyResult:
    """Output of assembling a program."""

    words: Dict[int, int]
    line_map: Dict[int, int]
    source_map: Dict[int, str]
    labels: Dict[str, int]


def _parse_int(token: str, line_number: int) -> int:
    try:
        return int(token, 0)
    except ValueError as exc:
        raise AssemblerError(f"Invalid integer literal '{token}'", line_number) from exc


def _strip_comment(line: str) -> str:
    idx = line.find(";")
    if idx != -1:
        return line[:idx].strip()
    return line.strip()


def assemble(source: str) -> AssemblyResult:
    """Assemble source code into machine words for the 256-word RAM."""
    lines = source.splitlines()
    labels: Dict[str, int] = {}
    parsed_items: List[Tuple[int, int, str, List[str]]] = []  # (addr, line_no, op, operands)

    current_addr = 0

    # Pass 1: collect labels, directives, and instruction addresses
    for line_no, raw_line in enumerate(lines, start=1):
        clean = _strip_comment(raw_line)
        if not clean:
            continue

        # Handle optional label prefix (e.g. "loop:" or "loop: LOAD #1")
        while ":" in clean:
            colon_idx = clean.index(":")
            label_name = clean[:colon_idx].strip()
            if not label_name or not (label_name[0].isalpha() or label_name[0] == "_"):
                raise AssemblerError(f"Invalid label name '{label_name}'", line_no)
            if not all(ch.isalnum() or ch == "_" for ch in label_name):
                raise AssemblerError(f"Invalid characters in label '{label_name}'", line_no)
            key = label_name.upper()
            if key in labels:
                raise AssemblerError(f"Duplicate label '{label_name}'", line_no)
            labels[key] = current_addr
            clean = clean[colon_idx + 1 :].strip()

        if not clean:
            continue

        parts = clean.split(None, 1)
        op = parts[0].upper()
        rest = parts[1].strip() if len(parts) > 1 else ""
        operands = [o.strip() for o in rest.split(",")] if rest else []

        if op == "ORG":
            if len(operands) != 1 or not operands[0]:
                raise AssemblerError("ORG requires exactly one address operand", line_no)
            addr = _parse_int(operands[0], line_no)
            if not (0 <= addr < RAM_SIZE):
                raise AssemblerError(f"ORG address {addr} out of range (0..{RAM_SIZE - 1})", line_no)
            current_addr = addr
            continue

        if op in ("DATA", "WORD"):
            if not operands or any(o == "" for o in operands):
                raise AssemblerError(f"{op} requires at least one numeric value", line_no)
            for val_tok in operands:
                if current_addr >= RAM_SIZE:
                    raise AssemblerError(f"Program exceeds {RAM_SIZE}-word RAM", line_no)
                parsed_items.append((current_addr, line_no, "DATA", [val_tok]))
                current_addr += 1
            continue

        if op not in OPCODE_NAMES:
            raise AssemblerError(f"Unknown instruction '{op}'", line_no)

        if current_addr >= RAM_SIZE:
            raise AssemblerError(f"Program exceeds {RAM_SIZE}-word RAM", line_no)

        parsed_items.append((current_addr, line_no, op, operands))
        current_addr += 1

    # Pass 2: resolve labels and encode instructions
    words: Dict[int, int] = {}
    line_map: Dict[int, int] = {}
    source_map: Dict[int, str] = {}

    for addr, line_no, op, operands in parsed_items:
        if op == "DATA":
            val = _parse_int(operands[0], line_no)
            words[addr] = val
            source_map[addr] = f"DATA {val}"
            continue

        opcode = OPCODE_NAMES[op]
        reg = REG_MAP["AC"]
        mode = MODE_IMPLIED
        operand = 0

        if opcode == OP_HALT:
            if operands:
                raise AssemblerError("HALT does not take any operands", line_no)

        elif opcode in (OP_JMP, OP_JLT, OP_JGT, OP_JEQ):
            if len(operands) != 1 or not operands[0]:
                raise AssemblerError(f"{op} requires 1 target label or address", line_no)
            target = operands[0]
            if target.upper() in labels:
                operand = labels[target.upper()]
            else:
                operand = _parse_int(target, line_no)
            if not (0 <= operand < RAM_SIZE):
                raise AssemblerError(f"Jump target {operand} out of RAM range (0..{RAM_SIZE - 1})", line_no)
            mode = MODE_DIRECT

        elif opcode in (OP_IN, OP_OUT):
            if len(operands) == 1 and operands[0]:
                port_tok = operands[0]
            elif len(operands) == 2:
                reg_tok = operands[0].upper()
                if reg_tok not in REG_MAP:
                    raise AssemblerError(f"Invalid register '{operands[0]}'", line_no)
                reg = REG_MAP[reg_tok]
                port_tok = operands[1]
            else:
                raise AssemblerError(f"{op} requires 1 port or (reg, port)", line_no)
            operand = _parse_int(port_tok, line_no)
            if not (0 <= operand <= 15):
                raise AssemblerError(f"Port number {operand} out of range (0..15)", line_no)
            mode = MODE_IMMEDIATE

        else:
            # LOAD, STORE, ADD, SUB, AND, OR, CMP
            if len(operands) == 1 and operands[0]:
                src_tok = operands[0]
            elif len(operands) == 2:
                reg_tok = operands[0].upper()
                if reg_tok not in REG_MAP:
                    raise AssemblerError(f"Invalid destination register '{operands[0]}'", line_no)
                reg = REG_MAP[reg_tok]
                src_tok = operands[1]
            else:
                raise AssemblerError(f"{op} requires 1 or 2 operands", line_no)

            mode, operand = _parse_src_operand(src_tok, labels, line_no, allow_immediate=(opcode != OP_STORE))

        encoded = encode_instruction(opcode, reg, mode, operand)
        words[addr] = encoded
        line_map[addr] = line_no
        source_map[addr] = _strip_comment(lines[line_no - 1])

    return AssemblyResult(words=words, line_map=line_map, source_map=source_map, labels=labels)


def _parse_src_operand(
    token: str, labels: Dict[str, int], line_number: int, allow_immediate: bool
) -> Tuple[int, int]:
    """Parse an operand token into (addressing_mode, value)."""
    if not token:
        raise AssemblerError("Missing operand", line_number)

    upper = token.upper()

    # Immediate: #value
    if token.startswith("#"):
        if not allow_immediate:
            raise AssemblerError("STORE cannot use an immediate '#' operand", line_number)
        val = _parse_int(token[1:].strip(), line_number)
        if not (-32768 <= val <= 32767):
            raise AssemblerError(f"Immediate value {val} out of 16-bit signed range (-32768..32767)", line_number)
        return MODE_IMMEDIATE, val

    # Bracketed: [R0] or [addr] or [label]
    if token.startswith("[") and token.endswith("]"):
        inner = token[1:-1].strip()
        inner_upper = inner.upper()
        if inner_upper in ("R0", "R1", "R2", "R3"):
            return MODE_REG_INDIRECT, REG_MAP[inner_upper]
        if inner_upper in labels:
            return MODE_DIRECT, labels[inner_upper]
        addr = _parse_int(inner, line_number)
        if not (0 <= addr < RAM_SIZE):
            raise AssemblerError(f"Memory address {addr} out of range (0..{RAM_SIZE - 1})", line_number)
        return MODE_DIRECT, addr

    # Register direct: R0..R3 or AC
    if upper in REG_MAP:
        return MODE_REGISTER, REG_MAP[upper]

    # Label direct
    if upper in labels:
        return MODE_DIRECT, labels[upper]

    # Plain numeric direct address
    if token[0].isdigit() or (token[0] == "-" and len(token) > 1):
        addr = _parse_int(token, line_number)
        if not (0 <= addr < RAM_SIZE):
            raise AssemblerError(f"Memory address {addr} out of range (0..{RAM_SIZE - 1})", line_number)
        return MODE_DIRECT, addr

    raise AssemblerError(f"Undefined label or invalid operand '{token}'", line_number)
