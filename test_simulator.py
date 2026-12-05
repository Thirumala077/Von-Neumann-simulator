"""Unit and integration tests for the Von Neumann Processor Simulator."""

from pathlib import Path
import unittest

from assembler import AssemblerError, assemble
from cpu import CPU
from io_devices import IOController, QC_ACCEPT, QC_REJECT
from memory import MemorySystem, RAM_SIZE, ROM_SIZE
from pipeline import simulate_pipeline


EXAMPLES_DIR = Path(__file__).resolve().parent / "examples"


class TestMemoryAndCache(unittest.TestCase):
    def test_ram_rom_and_cache_amat(self) -> None:
        mem = MemorySystem(hit_time=1.0, miss_penalty=10.0)
        self.assertEqual(len(mem.ram), RAM_SIZE)
        self.assertEqual(len(mem.rom), ROM_SIZE)
        self.assertEqual(mem.read_rom(0), 0xB007)

        # First read at addr 0 -> miss; second read at addr 0 -> hit
        mem.write_ram(0, 42)  # miss (write-allocate)
        val = mem.read_ram(0)  # hit
        self.assertEqual(val, 42)
        self.assertEqual(mem.cache.hits, 1)
        self.assertEqual(mem.cache.misses, 1)
        self.assertAlmostEqual(mem.cache.hit_rate, 0.5)
        self.assertAlmostEqual(mem.cache.average_memory_access_time, 6.0)
        self.assertEqual(len(mem.access_log), 3)  # ROM read + RAM write + RAM read

    def test_invalid_address_raises(self) -> None:
        mem = MemorySystem()
        with self.assertRaises(ValueError):
            mem.read_ram(256)
        with self.assertRaises(ValueError):
            mem.read_rom(-1)


class TestAssembler(unittest.TestCase):
    def test_invalid_instruction_reports_line_number(self) -> None:
        src = "LOAD #10\nFOOBAR #5\nHALT\n"
        with self.assertRaises(AssemblerError) as ctx:
            assemble(src)
        self.assertEqual(ctx.exception.line_number, 2)

    def test_undefined_label_reports_line_number(self) -> None:
        src = "LOAD #1\nADD #2\nJMP nowhere\n"
        with self.assertRaises(AssemblerError) as ctx:
            assemble(src)
        self.assertEqual(ctx.exception.line_number, 3)


class TestCPUAndALU(unittest.TestCase):
    def test_alu_operations_and_flags(self) -> None:
        mem = MemorySystem()
        io = IOController()
        cpu = CPU(mem, io)
        src = """
            LOAD AC, #10
            ADD AC, #5
            SUB AC, #20
            LOAD R0, #0b1100
            AND R0, #0b1010
            OR R0, #0b0001
            CMP AC, #-5
            HALT
        """
        res = assemble(src)
        mem.load_program(res.words)
        while not cpu.halted:
            cpu.step()
        self.assertEqual(cpu.ac, -5)
        self.assertEqual(cpu.gpr[0], 0b1001)
        self.assertTrue(cpu.flags.zero)


class TestExamplePrograms(unittest.TestCase):
    def _run_example(self, filename: str, weight: int = 500, temp: int = 25) -> tuple[CPU, IOController]:
        src = (EXAMPLES_DIR / filename).read_text(encoding="utf-8")
        res = assemble(src)
        mem = MemorySystem()
        io = IOController(weight=weight, temperature=temp)
        cpu = CPU(mem, io)
        mem.load_program(res.words)
        steps = 0
        while not cpu.halted and steps < 500:
            cpu.step()
            steps += 1
        self.assertTrue(cpu.halted, f"{filename} did not halt")
        return cpu, io

    def test_counting_loop(self) -> None:
        cpu, _ = self._run_example("counting_loop.asm")
        self.assertEqual(cpu.gpr[0], 10)
        self.assertEqual(cpu.ac, 10)
        self.assertEqual(cpu.memory.ram[50], 10)

    def test_sum_of_array(self) -> None:
        cpu, _ = self._run_example("sum_of_array.asm")
        self.assertEqual(cpu.ac, 100)  # 12 + 25 + 8 + 15 + 40 = 100
        self.assertEqual(cpu.memory.ram[60], 100)

    def test_weight_check_accept_and_reject(self) -> None:
        _, io_ok = self._run_example("weight_check.asm", weight=500)
        self.assertEqual(io_ok.qc_status, QC_ACCEPT)

        _, io_low = self._run_example("weight_check.asm", weight=400)
        self.assertEqual(io_low.qc_status, QC_REJECT)

    def test_quality_control_reference_encodings(self) -> None:
        src = (EXAMPLES_DIR / "quality_control_demo.asm").read_text(encoding="utf-8")
        res = assemble(src)
        expected = {
            0: 0x0C010000,   # IN R0, 0
            1: 0x07020028,   # CMP R0, weight_min
            2: 0x09F2000E,   # JLT reject
            3: 0x07020029,   # CMP R0, weight_max
            4: 0x0AF2000E,   # JGT reject
            5: 0x0C110001,   # IN R1, 1
            10: 0x01F10001,  # accept: LOAD AC, #1
            11: 0x0DF10002,  # OUT AC, 2
            12: 0x02F2002C,  # STORE AC, result
            13: 0x00F00000,  # HALT
            14: 0x01F10002,  # reject: LOAD AC, #2
        }
        for addr, word in expected.items():
            self.assertEqual(
                res.words[addr],
                word,
                f"Mismatch at addr {addr:03d}: got 0x{res.words[addr]:08X}, expected 0x{word:08X}",
            )

    def test_quality_control_demo(self) -> None:
        cases = [
            # (weight, temp, expected_port2, expected_instrs, expected_ram_result)
            (500, 25, QC_ACCEPT, 14, 1),
            (400, 25, QC_REJECT, 7, 2),
            (600, 25, QC_REJECT, 9, 2),
            (500, 15, QC_REJECT, 12, 2),
            (500, 35, QC_REJECT, 14, 2),
            # Inclusive boundary limits
            (450, 18, QC_ACCEPT, 14, 1),
            (550, 32, QC_ACCEPT, 14, 1),
        ]
        for weight, temp, exp_port, exp_instrs, exp_ram in cases:
            cpu, io = self._run_example("quality_control_demo.asm", weight=weight, temp=temp)
            self.assertEqual(io.qc_status, exp_port, f"Failed port2 for ({weight}, {temp})")
            self.assertEqual(cpu.instruction_count, exp_instrs, f"Failed instr count for ({weight}, {temp})")
            self.assertEqual(cpu.memory.ram[44], exp_ram, f"Failed RAM[44] for ({weight}, {temp})")


class TestInterruptsDMAAndPipeline(unittest.TestCase):
    def test_irq_vs_dma_transfer(self) -> None:
        mem = MemorySystem()
        io = IOController(weight=510, temperature=24)

        irq_res = io.run_interrupt_driven_transfer(mem, dest_addr=224, count=16)
        dma_res = io.run_dma_transfer(mem, dest_addr=224, count=16)

        self.assertEqual(irq_res.words_transferred, 16)
        self.assertEqual(dma_res.words_transferred, 16)
        self.assertLess(dma_res.cpu_instructions, irq_res.cpu_instructions)
        self.assertEqual(irq_res.cpu_instructions, 80)
        self.assertEqual(dma_res.cpu_instructions, 5)

    def test_pipeline_speedup(self) -> None:
        mem = MemorySystem()
        io = IOController()
        cpu = CPU(mem, io)
        src = (EXAMPLES_DIR / "quality_control_demo.asm").read_text(encoding="utf-8")
        mem.load_program(assemble(src).words)
        while not cpu.halted:
            cpu.step()
        pipe = simulate_pipeline(cpu.execution_history)
        self.assertGreater(pipe.speedup, 1.0)
        self.assertEqual(pipe.non_pipelined_cycles, len(cpu.execution_history) * 4)


if __name__ == "__main__":
    unittest.main()
