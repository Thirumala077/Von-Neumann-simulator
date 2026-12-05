# Von Neumann Processor Simulator & Industrial Control Demo

An interactive Computer Organization and Architecture (COA) teaching tool built with Python 3.10+ and Tkinter (standard library only, no external packages).

## Features
- **Von Neumann CPU (`cpu.py`)**: Registers (`PC`, `IR`, `MAR`, `MBR`, `AC`, `R0`–`R3`), Status Flags (`Zero`, `Negative`, `Carry`), ALU (`ADD`, `SUB`, `AND`, `OR`, `CMP`), and a step-by-step Fetch–Decode–Execute control unit.
- **Assembly Language & Parser (`assembler.py`)**: Two-pass assembler supporting `LOAD`, `STORE`, `ADD`, `SUB`, `AND`, `OR`, `CMP`, `JMP`, `JLT`, `JGT`, `JEQ`, `IN`, `OUT`, `HALT`, labels, `ORG`, `DATA`, and line-numbered error reporting.
- **Memory Hierarchy (`memory.py`)**: 256-word RAM, 16-word Boot ROM, live Memory Access Log, and an 8-line Direct-Mapped Cache with configurable hit time and miss penalty, tracking hits, misses, hit rate, and AMAT (`hit_time + miss_rate * miss_penalty`).
- **Interrupts & DMA (`io_devices.py`)**: Simulated industrial weight/temperature sensor with IRQ support, QC output port (`ACCEPT` / `REJECT`), and a side-by-side 16-word buffer transfer comparison between Interrupt-Driven I/O and DMA.
- **4-Stage Pipeline View (`pipeline.py`)**: Cycle-by-cycle `IF`, `ID`, `EX`, `WB` table with data/control hazard stalls, total cycles, and speedup vs. non-pipelined execution.
- **Tkinter GUI (`gui.py`)**: Step, Run (with speed slider), Reset, live register/flag/memory/cache views, program highlighting, `.asm` load/save, and performance statistics (instruction count, CPI, MIPS).

## Requirements & Setup
- **Python 3.10+** with **Tkinter** (included in standard Python installers on Windows/macOS; on some Linux distributions install `python3-tk`).
- No third-party packages required.

## How to Run
From the project root directory:
```bash
python main.py
```

## Loading & Running Examples
1. On startup, the **Quality-Control Demo** (`examples/quality_control_demo.asm`) is loaded automatically.
2. Adjust the **Weight Sensor (Port 0)** and **Temp Sensor (Port 1)** sliders in the center panel, then click **Step** repeatedly (or **Run**) to watch the Fetch–Decode–Execute cycle send `ACCEPT` or `REJECT` to Output Port 2.
3. To switch programs, select any built-in example from the **Example** dropdown in the top toolbar:
   - `Quality-Control Demo` (`examples/quality_control_demo.asm`)
   - `Counting Loop` (`examples/counting_loop.asm`)
   - `Weight Check` (`examples/weight_check.asm`)
   - `Sum of Array` (`examples/sum_of_array.asm`)
4. You can also load or save your own `.asm` files with **Load .asm** and **Save .asm**.

## Running Automated Tests
```bash
python -m unittest test_simulator.py -v
```
