"""Tkinter GUI for the Von Neumann Processor Simulator & Industrial Control Demo."""

from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Dict, Optional

from assembler import AssemblyResult, AssemblerError, assemble, decode_instruction
from cpu import CPU
from io_devices import IOController, QC_ACCEPT, QC_REJECT
from memory import MemorySystem, RAM_SIZE, ROM_SIZE
from pipeline import simulate_pipeline


EXAMPLES_DIR = Path(__file__).resolve().parent / "examples"

EXAMPLE_FILES = {
    "Quality-Control Demo": "quality_control_demo.asm",
    "Counting Loop": "counting_loop.asm",
    "Weight Check": "weight_check.asm",
    "Sum of Array": "sum_of_array.asm",
}


class SimulatorGUI:
    """Main Tkinter application window."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Von Neumann Processor Simulator — Industrial Quality Control")
        self.root.geometry("1420x860")
        self.root.minsize(1150, 720)

        # Core simulation subsystems
        self.memory = MemorySystem(hit_time=1.0, miss_penalty=10.0)
        self.io = IOController(weight=500, temperature=25)
        self.cpu = CPU(self.memory, self.io)

        self.assembly: Optional[AssemblyResult] = None
        self.editor_dirty: bool = True
        self.running: bool = False
        self._after_id: Optional[str] = None
        self.current_file: Optional[Path] = None

        self._build_ui()
        self._load_example("Quality-Control Demo")
        self.refresh_all()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        style = ttk.Style()
        if "clam" in style.theme_names():
            style.theme_use("clam")

        self._build_toolbar()

        # Main 3-column paned layout
        paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=6, pady=4)

        left_frame = ttk.Frame(paned, width=420)
        center_frame = ttk.Frame(paned, width=360)
        right_frame = ttk.Frame(paned, width=600)

        paned.add(left_frame, weight=3)
        paned.add(center_frame, weight=2)
        paned.add(right_frame, weight=4)

        self._build_left_pane(left_frame)
        self._build_center_pane(center_frame)
        self._build_right_pane(right_frame)

        # Status bar
        self.status_var = tk.StringVar(value="Ready. Click 'Assemble & Load' or 'Step' to begin.")
        status_bar = ttk.Label(self.root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W, padding=(6, 3))
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)

    def _build_toolbar(self) -> None:
        bar = ttk.Frame(self.root, padding=(6, 4))
        bar.pack(fill=tk.X)

        ttk.Button(bar, text="Assemble & Load", command=self.assemble_and_load).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="Step", command=self.step_once).pack(side=tk.LEFT, padx=2)
        self.run_btn = ttk.Button(bar, text="Run", command=self.toggle_run)
        self.run_btn.pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="Reset", command=self.reset_cpu).pack(side=tk.LEFT, padx=2)

        ttk.Separator(bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)

        ttk.Label(bar, text="Speed (ms):").pack(side=tk.LEFT, padx=(2, 4))
        self.speed_var = tk.IntVar(value=250)
        speed_scale = ttk.Scale(bar, from_=50, to=1000, variable=self.speed_var, orient=tk.HORIZONTAL, length=120)
        speed_scale.pack(side=tk.LEFT, padx=2)
        self.speed_lbl = ttk.Label(bar, text="250 ms", width=7)
        self.speed_lbl.pack(side=tk.LEFT, padx=(2, 6))
        self.speed_var.trace_add("write", lambda *_: self.speed_lbl.config(text=f"{int(self.speed_var.get())} ms"))

        ttk.Separator(bar, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=8)

        ttk.Label(bar, text="Example:").pack(side=tk.LEFT, padx=(2, 4))
        self.example_var = tk.StringVar(value="Quality-Control Demo")
        example_cb = ttk.Combobox(
            bar,
            textvariable=self.example_var,
            values=list(EXAMPLE_FILES.keys()),
            state="readonly",
            width=20,
        )
        example_cb.pack(side=tk.LEFT, padx=2)
        example_cb.bind("<<ComboboxSelected>>", lambda _e: self._load_example(self.example_var.get()))

        ttk.Button(bar, text="Load .asm", command=self.load_file).pack(side=tk.LEFT, padx=(8, 2))
        ttk.Button(bar, text="Save .asm", command=self.save_file).pack(side=tk.LEFT, padx=2)

    def _build_left_pane(self, parent: ttk.Frame) -> None:
        # Program Editor
        editor_box = ttk.LabelFrame(parent, text="Assembly Program Editor", padding=4)
        editor_box.pack(fill=tk.BOTH, expand=True, pady=(0, 4))

        text_wrap = ttk.Frame(editor_box)
        text_wrap.pack(fill=tk.BOTH, expand=True)

        self.line_numbers = tk.Text(
            text_wrap,
            width=4,
            padx=4,
            takefocus=0,
            border=0,
            background="#f0f0f0",
            foreground="#666666",
            state=tk.DISABLED,
            font=("Consolas", 10),
        )
        self.line_numbers.pack(side=tk.LEFT, fill=tk.Y)

        self.editor = tk.Text(
            text_wrap,
            wrap=tk.NONE,
            undo=True,
            font=("Consolas", 10),
            padx=6,
            pady=4,
        )
        self.editor.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        yscroll = ttk.Scrollbar(text_wrap, orient=tk.VERTICAL, command=self._on_editor_scroll)
        yscroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.editor.configure(yscrollcommand=lambda *args: (yscroll.set(*args), self.line_numbers.yview_moveto(args[0])))

        self.editor.tag_configure("current_pc", background="#fff3a8")
        self.editor.tag_configure("error_line", background="#ffd6d6")
        self.editor.bind("<<Modified>>", self._on_editor_modified)
        self.editor.bind("<KeyRelease>", lambda _e: self._update_line_numbers())

        # Fetch-Decode-Execute Cycle Trace
        trace_box = ttk.LabelFrame(parent, text="Fetch-Decode-Execute Cycle Log", padding=4)
        trace_box.pack(fill=tk.BOTH, expand=False, pady=(4, 0))
        self.trace_list = tk.Listbox(trace_box, height=9, font=("Consolas", 9))
        trace_scroll = ttk.Scrollbar(trace_box, orient=tk.VERTICAL, command=self.trace_list.yview)
        self.trace_list.configure(yscrollcommand=trace_scroll.set)
        self.trace_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        trace_scroll.pack(side=tk.RIGHT, fill=tk.Y)

    def _build_center_pane(self, parent: ttk.Frame) -> None:
        # Registers
        reg_box = ttk.LabelFrame(parent, text="CPU Registers", padding=6)
        reg_box.pack(fill=tk.X, pady=(0, 4))

        self.reg_vars: Dict[str, tk.StringVar] = {}
        reg_names = ["PC", "IR", "MAR", "MBR", "AC", "R0", "R1", "R2", "R3"]
        for i, name in enumerate(reg_names):
            var = tk.StringVar(value="0")
            self.reg_vars[name] = var
            row = i // 2 if name != "IR" else 4
            col = (i % 2) * 2 if name != "IR" else 0
            if name == "IR":
                ttk.Label(reg_box, text="IR:", font=("Consolas", 10, "bold")).grid(row=5, column=0, sticky=tk.W, pady=2)
                ttk.Label(reg_box, textvariable=var, font=("Consolas", 9)).grid(
                    row=5, column=1, columnspan=3, sticky=tk.W, pady=2
                )
            else:
                r = i if i < 1 else (i - 1) // 2
                # Clean explicit 2-column grid for PC, MAR, MBR, AC, R0..R3
                pass

        # Rebuild clean grid layout for registers
        for widget in reg_box.winfo_children():
            widget.destroy()

        grid_regs = [
            ("PC", 0, 0), ("AC", 0, 2),
            ("MAR", 1, 0), ("MBR", 1, 2),
            ("R0", 2, 0), ("R1", 2, 2),
            ("R2", 3, 0), ("R3", 3, 2),
        ]
        for name, r, c in grid_regs:
            ttk.Label(reg_box, text=f"{name}:", font=("Consolas", 10, "bold")).grid(row=r, column=c, sticky=tk.W, padx=(2, 4), pady=2)
            ttk.Label(reg_box, textvariable=self.reg_vars[name], font=("Consolas", 10), width=13, relief=tk.GROOVE, anchor=tk.E, padding=(4, 1)).grid(
                row=r, column=c + 1, sticky=tk.EW, padx=(0, 8), pady=2
            )

        ttk.Label(reg_box, text="IR:", font=("Consolas", 10, "bold")).grid(row=4, column=0, sticky=tk.W, padx=(2, 4), pady=2)
        ttk.Label(reg_box, textvariable=self.reg_vars["IR"], font=("Consolas", 9), relief=tk.GROOVE, anchor=tk.W, padding=(4, 1)).grid(
            row=4, column=1, columnspan=3, sticky=tk.EW, padx=(0, 8), pady=2
        )
        reg_box.columnconfigure(1, weight=1)
        reg_box.columnconfigure(3, weight=1)

        # Flags
        flag_box = ttk.LabelFrame(parent, text="Status Flags", padding=6)
        flag_box.pack(fill=tk.X, pady=4)
        self.flag_labels: Dict[str, tk.Label] = {}
        for idx, fname in enumerate(("Zero (Z)", "Negative (N)", "Carry (C)")):
            lbl = tk.Label(
                flag_box,
                text=f"{fname}: 0",
                font=("Consolas", 9, "bold"),
                bg="#e0e0e0",
                fg="#222222",
                relief=tk.RIDGE,
                padx=8,
                pady=3,
            )
            lbl.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=3)
            self.flag_labels[fname] = lbl

        # Statistics Panel
        stat_box = ttk.LabelFrame(parent, text="Performance Statistics", padding=6)
        stat_box.pack(fill=tk.X, pady=4)

        self.stat_instr_var = tk.StringVar(value="0")
        self.stat_cycles_var = tk.StringVar(value="0")
        self.stat_cpi_var = tk.StringVar(value="0.00")
        self.stat_mips_var = tk.StringVar(value="0.00")
        self.clock_mhz_var = tk.StringVar(value="10.0")

        stats_grid = [
            ("Instructions:", self.stat_instr_var, 0, 0),
            ("Total Cycles:", self.stat_cycles_var, 0, 2),
            ("CPI:", self.stat_cpi_var, 1, 0),
            ("MIPS:", self.stat_mips_var, 1, 2),
        ]
        for label, var, r, c in stats_grid:
            ttk.Label(stat_box, text=label).grid(row=r, column=c, sticky=tk.W, padx=(2, 4), pady=2)
            ttk.Label(stat_box, textvariable=var, font=("Consolas", 10, "bold")).grid(row=r, column=c + 1, sticky=tk.W, padx=(0, 10), pady=2)

        ttk.Label(stat_box, text="Clock (MHz):").grid(row=2, column=0, sticky=tk.W, padx=(2, 4), pady=2)
        clock_entry = ttk.Entry(stat_box, textvariable=self.clock_mhz_var, width=8)
        clock_entry.grid(row=2, column=1, sticky=tk.W, pady=2)
        ttk.Button(stat_box, text="Apply", command=self._apply_clock_speed).grid(row=2, column=2, sticky=tk.W, padx=4, pady=2)

        # Industrial Quality-Control Sensors & Output Port
        qc_box = ttk.LabelFrame(parent, text="Industrial Quality-Control Line (Sensors & Port 2)", padding=6)
        qc_box.pack(fill=tk.BOTH, expand=True, pady=(4, 0))

        # Weight slider
        ttk.Label(qc_box, text="Weight Sensor (Port 0, g) [Limit 450..550]:").pack(anchor=tk.W)
        w_row = ttk.Frame(qc_box)
        w_row.pack(fill=tk.X, pady=(0, 6))
        self.weight_var = tk.IntVar(value=500)
        ttk.Scale(w_row, from_=300, to=700, variable=self.weight_var, orient=tk.HORIZONTAL, command=lambda _v: self._update_sensors()).pack(
            side=tk.LEFT, fill=tk.X, expand=True
        )
        self.weight_lbl = ttk.Label(w_row, text="500 g", width=7, font=("Consolas", 10, "bold"))
        self.weight_lbl.pack(side=tk.RIGHT, padx=4)

        # Temperature slider
        ttk.Label(qc_box, text="Temp Sensor (Port 1, °C) [Limit 18..32]:").pack(anchor=tk.W)
        t_row = ttk.Frame(qc_box)
        t_row.pack(fill=tk.X, pady=(0, 8))
        self.temp_var = tk.IntVar(value=25)
        ttk.Scale(t_row, from_=0, to=60, variable=self.temp_var, orient=tk.HORIZONTAL, command=lambda _v: self._update_sensors()).pack(
            side=tk.LEFT, fill=tk.X, expand=True
        )
        self.temp_lbl = ttk.Label(t_row, text="25 °C", width=7, font=("Consolas", 10, "bold"))
        self.temp_lbl.pack(side=tk.RIGHT, padx=4)

        # QC Output Port indicator
        self.qc_indicator = tk.Label(
            qc_box,
            text="OUTPUT PORT 2: IDLE",
            font=("Segoe UI", 12, "bold"),
            bg="#d9d9d9",
            fg="#222222",
            relief=tk.RIDGE,
            pady=8,
        )
        self.qc_indicator.pack(fill=tk.X, pady=(2, 6))

        ttk.Label(qc_box, text="I/O Port Activity:").pack(anchor=tk.W)
        self.io_log_list = tk.Listbox(qc_box, height=5, font=("Consolas", 8))
        self.io_log_list.pack(fill=tk.BOTH, expand=True)

    def _build_right_pane(self, parent: ttk.Frame) -> None:
        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        self._build_memory_tab()
        self._build_cache_tab()
        self._build_io_dma_tab()
        self._build_pipeline_tab()

    def _build_memory_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=6)
        self.notebook.add(tab, text="Memory (RAM & ROM)")

        # Top: RAM & ROM side by side
        top = ttk.PanedWindow(tab, orient=tk.HORIZONTAL)
        top.pack(fill=tk.BOTH, expand=True)

        ram_frame = ttk.LabelFrame(top, text="RAM (256 Words: 0..255)", padding=4)
        rom_frame = ttk.LabelFrame(top, text="Boot ROM (16 Words)", padding=4)
        top.add(ram_frame, weight=3)
        top.add(rom_frame, weight=1)

        self.ram_tree = ttk.Treeview(ram_frame, columns=("addr", "hex", "dec", "asm"), show="headings", height=14)
        for col, title, w in [("addr", "Addr", 55), ("hex", "Hex", 95), ("dec", "Signed", 75), ("asm", "Instruction / Data", 170)]:
            self.ram_tree.heading(col, text=title)
            self.ram_tree.column(col, width=w, anchor=tk.W if col == "asm" else tk.CENTER)
        ram_scroll = ttk.Scrollbar(ram_frame, orient=tk.VERTICAL, command=self.ram_tree.yview)
        self.ram_tree.configure(yscrollcommand=ram_scroll.set)
        self.ram_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        ram_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.ram_tree.tag_configure("pc_row", background="#fff3a8")
        self.ram_tree.tag_configure("mar_row", background="#d6ecff")

        self.rom_tree = ttk.Treeview(rom_frame, columns=("addr", "hex", "dec"), show="headings", height=14)
        for col, title, w in [("addr", "Addr", 45), ("hex", "Hex", 75), ("dec", "Value", 60)]:
            self.rom_tree.heading(col, text=title)
            self.rom_tree.column(col, width=w, anchor=tk.CENTER)
        self.rom_tree.pack(fill=tk.BOTH, expand=True)

        # Bottom: Memory Access Log
        log_frame = ttk.LabelFrame(tab, text="Memory Access Log (Address & Data)", padding=4)
        log_frame.pack(fill=tk.BOTH, expand=False, pady=(6, 0))
        self.mem_log_tree = ttk.Treeview(
            log_frame,
            columns=("step", "op", "region", "addr", "data", "cache"),
            show="headings",
            height=7,
        )
        for col, title, w in [
            ("step", "#", 45),
            ("op", "Op", 60),
            ("region", "Region", 60),
            ("addr", "Address", 75),
            ("data", "Data", 110),
            ("cache", "Cache", 70),
        ]:
            self.mem_log_tree.heading(col, text=title)
            self.mem_log_tree.column(col, width=w, anchor=tk.CENTER)
        mem_scroll = ttk.Scrollbar(log_frame, orient=tk.VERTICAL, command=self.mem_log_tree.yview)
        self.mem_log_tree.configure(yscrollcommand=mem_scroll.set)
        self.mem_log_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        mem_scroll.pack(side=tk.RIGHT, fill=tk.Y)

    def _build_cache_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=6)
        self.notebook.add(tab, text="Cache (8-Line Direct-Mapped)")

        cfg_frame = ttk.LabelFrame(tab, text="Cache Timing Configuration", padding=6)
        cfg_frame.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(cfg_frame, text="Hit Time (cycles):").pack(side=tk.LEFT, padx=(2, 4))
        self.hit_time_var = tk.StringVar(value="1.0")
        ttk.Entry(cfg_frame, textvariable=self.hit_time_var, width=7).pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(cfg_frame, text="Miss Penalty (cycles):").pack(side=tk.LEFT, padx=(2, 4))
        self.miss_penalty_var = tk.StringVar(value="10.0")
        ttk.Entry(cfg_frame, textvariable=self.miss_penalty_var, width=7).pack(side=tk.LEFT, padx=(0, 12))

        ttk.Button(cfg_frame, text="Apply Times", command=self._apply_cache_times).pack(side=tk.LEFT)

        # Cache Table
        table_frame = ttk.LabelFrame(tab, text="8-Line Direct-Mapped Cache Table (Index = Addr mod 8)", padding=4)
        table_frame.pack(fill=tk.BOTH, expand=True)

        self.cache_tree = ttk.Treeview(table_frame, columns=("index", "valid", "tag", "data"), show="headings", height=9)
        for col, title, w in [("index", "Line Index", 90), ("valid", "Valid", 70), ("tag", "Tag", 80), ("data", "Cached Word (Hex / Dec)", 200)]:
            self.cache_tree.heading(col, text=title)
            self.cache_tree.column(col, width=w, anchor=tk.CENTER)
        self.cache_tree.pack(fill=tk.BOTH, expand=True)

        # Cache Metrics
        metrics_frame = ttk.LabelFrame(tab, text="Cache Performance & Average Memory Access Time (AMAT)", padding=8)
        metrics_frame.pack(fill=tk.X, pady=(6, 0))

        self.cache_hits_var = tk.StringVar(value="0")
        self.cache_misses_var = tk.StringVar(value="0")
        self.cache_hit_rate_var = tk.StringVar(value="0.0%")
        self.cache_amat_var = tk.StringVar(value="1.00 cycles")

        for col, (lbl, var) in enumerate(
            [
                ("Hits:", self.cache_hits_var),
                ("Misses:", self.cache_misses_var),
                ("Hit Rate:", self.cache_hit_rate_var),
                ("AMAT (hit + miss_rate × penalty):", self.cache_amat_var),
            ]
        ):
            ttk.Label(metrics_frame, text=lbl).grid(row=col // 2, column=(col % 2) * 2, sticky=tk.W, padx=6, pady=3)
            ttk.Label(metrics_frame, textvariable=var, font=("Consolas", 10, "bold")).grid(
                row=col // 2, column=(col % 2) * 2 + 1, sticky=tk.W, padx=(0, 18), pady=3
            )

    def _build_io_dma_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=6)
        self.notebook.add(tab, text="Interrupts & DMA")

        ctrl_frame = ttk.LabelFrame(tab, text="Sensor Interrupt & 16-Word Buffer Transfer Controls", padding=6)
        ctrl_frame.pack(fill=tk.X, pady=(0, 6))

        ttk.Button(ctrl_frame, text="Raise Sensor Interrupt (IRQ)", command=self._raise_sensor_irq).pack(side=tk.LEFT, padx=3)
        ttk.Button(ctrl_frame, text="Run Interrupt-Driven I/O (16 words)", command=self._run_irq_transfer).pack(side=tk.LEFT, padx=3)
        ttk.Button(ctrl_frame, text="Run DMA Transfer (16 words)", command=self._run_dma_transfer).pack(side=tk.LEFT, padx=3)

        self.irq_status_var = tk.StringVar(value="IRQ Pending: No | Raised: 0 | Serviced: 0")
        ttk.Label(tab, textvariable=self.irq_status_var, font=("Consolas", 9, "bold")).pack(anchor=tk.W, pady=(0, 4))

        # Comparison table
        cmp_frame = ttk.LabelFrame(tab, text="CPU Instruction Comparison: Interrupt-Driven I/O vs DMA (16-Word Buffer -> RAM[224..239])", padding=4)
        cmp_frame.pack(fill=tk.X, pady=(0, 6))

        self.dma_cmp_tree = ttk.Treeview(
            cmp_frame,
            columns=("method", "words", "irqs", "cpu_instrs", "saving"),
            show="headings",
            height=3,
        )
        for col, title, w in [
            ("method", "Transfer Method", 160),
            ("words", "Words", 65),
            ("irqs", "Interrupts", 80),
            ("cpu_instrs", "CPU Instructions", 120),
            ("saving", "Notes / Overhead", 160),
        ]:
            self.dma_cmp_tree.heading(col, text=title)
            self.dma_cmp_tree.column(col, width=w, anchor=tk.CENTER if col != "method" else tk.W)
        self.dma_cmp_tree.pack(fill=tk.X)

        # Detailed transfer trace
        trace_frame = ttk.LabelFrame(tab, text="Transfer Execution Trace", padding=4)
        trace_frame.pack(fill=tk.BOTH, expand=True)
        self.dma_trace_list = tk.Listbox(trace_frame, font=("Consolas", 9))
        dma_scroll = ttk.Scrollbar(trace_frame, orient=tk.VERTICAL, command=self.dma_trace_list.yview)
        self.dma_trace_list.configure(yscrollcommand=dma_scroll.set)
        self.dma_trace_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        dma_scroll.pack(side=tk.RIGHT, fill=tk.Y)

    def _build_pipeline_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=6)
        self.notebook.add(tab, text="4-Stage Pipeline (IF, ID, EX, WB)")

        summary_frame = ttk.LabelFrame(tab, text="Pipeline Metrics & Speedup", padding=6)
        summary_frame.pack(fill=tk.X, pady=(0, 6))

        self.pipe_summary_var = tk.StringVar(
            value="Instructions: 0 | Non-Pipelined: 0 cycles | Pipelined: 0 cycles | Stalls: 0 | Speedup: 0.00x"
        )
        ttk.Label(summary_frame, textvariable=self.pipe_summary_var, font=("Consolas", 10, "bold")).pack(anchor=tk.W)

        table_frame = ttk.LabelFrame(tab, text="Cycle-by-Cycle Pipeline Diagram", padding=4)
        table_frame.pack(fill=tk.BOTH, expand=True)

        self.pipe_tree = ttk.Treeview(table_frame, show="headings")
        yscroll = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.pipe_tree.yview)
        xscroll = ttk.Scrollbar(table_frame, orient=tk.HORIZONTAL, command=self.pipe_tree.xview)
        self.pipe_tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)

        self.pipe_tree.grid(row=0, column=0, sticky=tk.NSEW)
        yscroll.grid(row=0, column=1, sticky=tk.NS)
        xscroll.grid(row=1, column=0, sticky=tk.EW)
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)

    # ------------------------------------------------------------------
    # Editor & File Operations
    # ------------------------------------------------------------------
    def _on_editor_scroll(self, *args) -> None:
        self.editor.yview(*args)
        self.line_numbers.yview(*args)

    def _on_editor_modified(self, _event=None) -> None:
        if self.editor.edit_modified():
            self.editor_dirty = True
            self.editor.edit_modified(False)
            self._update_line_numbers()

    def _update_line_numbers(self) -> None:
        lines = int(self.editor.index("end-1c").split(".")[0])
        nums = "\n".join(str(i) for i in range(1, lines + 1))
        self.line_numbers.config(state=tk.NORMAL)
        self.line_numbers.delete("1.0", tk.END)
        self.line_numbers.insert("1.0", nums)
        self.line_numbers.config(state=tk.DISABLED)

    def _load_example(self, name: str) -> None:
        filename = EXAMPLE_FILES.get(name)
        if not filename:
            return
        path = EXAMPLES_DIR / filename
        if not path.exists():
            messagebox.showerror("Example Missing", f"Example file not found:\n{path}")
            return
        self._load_source_from_path(path)

    def _load_source_from_path(self, path: Path) -> None:
        try:
            content = path.read_text(encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("File Read Error", f"Could not read {path.name}:\n{exc}")
            return
        self.stop_run()
        self.current_file = path
        self.editor.delete("1.0", tk.END)
        self.editor.insert("1.0", content)
        self.editor.edit_modified(False)
        self.editor_dirty = True
        self._update_line_numbers()
        self.assemble_and_load()
        self.status_var.set(f"Loaded {path.name} and assembled into RAM.")

    def load_file(self) -> None:
        selected = filedialog.askopenfilename(
            title="Open Assembly Program",
            filetypes=[("Assembly Files", "*.asm"), ("All Files", "*.*")],
        )
        if selected:
            self._load_source_from_path(Path(selected))

    def save_file(self) -> None:
        selected = filedialog.asksaveasfilename(
            title="Save Assembly Program",
            defaultextension=".asm",
            filetypes=[("Assembly Files", "*.asm"), ("All Files", "*.*")],
        )
        if not selected:
            return
        path = Path(selected)
        try:
            path.write_text(self.editor.get("1.0", tk.END), encoding="utf-8")
            self.current_file = path
            self.status_var.set(f"Saved program to {path.name}.")
        except OSError as exc:
            messagebox.showerror("Save Error", f"Could not save file:\n{exc}")

    # ------------------------------------------------------------------
    # Execution Controls
    # ------------------------------------------------------------------
    def assemble_and_load(self) -> bool:
        self.stop_run()
        self.editor.tag_remove("error_line", "1.0", tk.END)
        source = self.editor.get("1.0", tk.END)
        try:
            result = assemble(source)
        except AssemblerError as exc:
            line = exc.line_number
            self.editor.tag_add("error_line", f"{line}.0", f"{line}.end+1c")
            self.editor.see(f"{line}.0")
            self.status_var.set(f"Assembly Error — Line {line}: {exc.message}")
            messagebox.showerror("Assembler Error", f"Line {line}: {exc.message}")
            return False

        self.assembly = result
        self.editor_dirty = False
        self.cpu.reset(clear_memory=True)
        self.memory.load_program(result.words)
        self.refresh_all()
        self.status_var.set(f"Assembled {len(result.words)} words into RAM. Ready at PC=0.")
        return True

    def step_once(self) -> None:
        if self.editor_dirty or self.assembly is None:
            if not self.assemble_and_load():
                return

        if self.cpu.halted:
            self.status_var.set("CPU is HALTED. Click Reset to run again.")
            return

        try:
            rec = self.cpu.step()
        except Exception as exc:
            self.stop_run()
            self.status_var.set(f"Runtime Error: {exc}")
            messagebox.showerror("Execution Error", str(exc))
            return

        self.refresh_all()
        if rec is not None:
            if self.cpu.halted:
                self.status_var.set(f"HALT reached after {self.cpu.instruction_count} instructions ({self.cpu.total_cycles} cycles).")
            else:
                self.status_var.set(f"Executed step {rec.step}: {rec.text}")

    def toggle_run(self) -> None:
        if self.running:
            self.stop_run()
            self.status_var.set("Execution paused.")
        else:
            if self.editor_dirty or self.assembly is None:
                if not self.assemble_and_load():
                    return
            if self.cpu.halted:
                self.status_var.set("CPU is HALTED. Click Reset to run again.")
                return
            self.running = True
            self.run_btn.config(text="Pause")
            self._run_tick()

    def _run_tick(self) -> None:
        if not self.running:
            return
        if self.cpu.halted:
            self.stop_run()
            self.status_var.set(f"Run complete: HALT after {self.cpu.instruction_count} instructions.")
            return
        self.step_once()
        if self.running and not self.cpu.halted:
            delay = max(20, int(self.speed_var.get()))
            self._after_id = self.root.after(delay, self._run_tick)
        else:
            self.stop_run()

    def stop_run(self) -> None:
        self.running = False
        if self._after_id is not None:
            self.root.after_cancel(self._after_id)
            self._after_id = None
        self.run_btn.config(text="Run")

    def reset_cpu(self) -> None:
        self.stop_run()
        if self.assembly is not None and not self.editor_dirty:
            self.cpu.reset(clear_memory=True)
            self.memory.load_program(self.assembly.words)
            self.refresh_all()
            self.status_var.set("CPU reset and program reloaded at PC=0.")
        else:
            self.assemble_and_load()

    # ------------------------------------------------------------------
    # Sensor, Cache, Clock, Interrupt & DMA Callbacks
    # ------------------------------------------------------------------
    def _update_sensors(self) -> None:
        w = int(self.weight_var.get())
        t = int(self.temp_var.get())
        self.io.sensor.set_readings(w, t)
        self.weight_lbl.config(text=f"{w} g")
        self.temp_lbl.config(text=f"{t} °C")

    def _apply_clock_speed(self) -> None:
        try:
            mhz = float(self.clock_mhz_var.get())
            if mhz <= 0:
                raise ValueError("Clock speed must be > 0 MHz.")
            self.cpu.clock_speed_mhz = mhz
            self._refresh_stats()
            self.status_var.set(f"Clock speed updated to {mhz:.2f} MHz.")
        except ValueError as exc:
            messagebox.showerror("Invalid Clock Speed", str(exc))

    def _apply_cache_times(self) -> None:
        try:
            hit = float(self.hit_time_var.get())
            miss = float(self.miss_penalty_var.get())
            self.memory.cache.configure(hit, miss)
            self._refresh_cache_tab()
            self.status_var.set(f"Cache times updated (hit={hit}, miss penalty={miss}).")
        except ValueError as exc:
            messagebox.showerror("Invalid Cache Timing", str(exc))

    def _raise_sensor_irq(self) -> None:
        self.io.sensor.raise_interrupt()
        self._refresh_io_dma_tab()
        self.status_var.set("Sensor interrupt (IRQ) raised; CPU will service it on next step.")

    def _run_irq_transfer(self) -> None:
        res = self.io.run_interrupt_driven_transfer(self.memory, dest_addr=224, count=16)
        self._refresh_memory_tab()
        self._refresh_cache_tab()
        self._refresh_io_dma_tab(trace_to_show=res.trace)
        self.status_var.set(f"Interrupt-Driven I/O transferred 16 words using {res.cpu_instructions} CPU instructions.")

    def _run_dma_transfer(self) -> None:
        res = self.io.run_dma_transfer(self.memory, dest_addr=224, count=16)
        self._refresh_memory_tab()
        self._refresh_io_dma_tab(trace_to_show=res.trace)
        self.status_var.set(f"DMA transferred 16 words using only {res.cpu_instructions} CPU instructions.")

    # ------------------------------------------------------------------
    # Refresh Views
    # ------------------------------------------------------------------
    def refresh_all(self) -> None:
        self._highlight_current_instruction()
        self._refresh_registers_and_flags()
        self._refresh_stats()
        self._refresh_io_panel()
        self._refresh_trace_log()
        self._refresh_memory_tab()
        self._refresh_cache_tab()
        self._refresh_io_dma_tab()
        self._refresh_pipeline_tab()

    def _highlight_current_instruction(self) -> None:
        self.editor.tag_remove("current_pc", "1.0", tk.END)
        if self.assembly is None or self.cpu.halted:
            return
        line = self.assembly.line_map.get(self.cpu.pc)
        if line is not None:
            self.editor.tag_add("current_pc", f"{line}.0", f"{line}.end+1c")
            self.editor.see(f"{line}.0")

    def _refresh_registers_and_flags(self) -> None:
        self.reg_vars["PC"].set(str(self.cpu.pc))
        self.reg_vars["MAR"].set(str(self.cpu.mar))
        self.reg_vars["MBR"].set(str(self.cpu.mbr))
        self.reg_vars["AC"].set(str(self.cpu.ac))
        for i in range(4):
            self.reg_vars[f"R{i}"].set(str(self.cpu.gpr[i]))

        if self.cpu.ir == 0 and self.cpu.instruction_count == 0:
            self.reg_vars["IR"].set("0x00000000 (IDLE)")
        else:
            decoded_str = decode_instruction(self.cpu.ir).format_text()
            self.reg_vars["IR"].set(f"0x{self.cpu.ir:08X} ({decoded_str})")

        flag_states = [
            ("Zero (Z)", self.cpu.flags.zero),
            ("Negative (N)", self.cpu.flags.negative),
            ("Carry (C)", self.cpu.flags.carry),
        ]
        for fname, active in flag_states:
            lbl = self.flag_labels[fname]
            lbl.config(
                text=f"{fname}: {int(active)}",
                bg="#b7ebb5" if active else "#e0e0e0",
                fg="#0d4a0b" if active else "#222222",
            )

    def _refresh_stats(self) -> None:
        self.stat_instr_var.set(str(self.cpu.instruction_count))
        self.stat_cycles_var.set(str(self.cpu.total_cycles))
        self.stat_cpi_var.set(f"{self.cpu.cpi:.2f}")
        self.stat_mips_var.set(f"{self.cpu.mips:.2f}")

    def _refresh_io_panel(self) -> None:
        status = self.io.qc_status
        if status == QC_ACCEPT:
            self.qc_indicator.config(text="OUTPUT PORT 2: ACCEPT", bg="#2e8b57", fg="#ffffff")
        elif status == QC_REJECT:
            self.qc_indicator.config(text="OUTPUT PORT 2: REJECT", bg="#c0392b", fg="#ffffff")
        else:
            self.qc_indicator.config(text="OUTPUT PORT 2: IDLE", bg="#d9d9d9", fg="#222222")

        self.io_log_list.delete(0, tk.END)
        for entry in self.io.io_log[-30:]:
            self.io_log_list.insert(tk.END, entry)
        if self.io.io_log:
            self.io_log_list.see(tk.END)

    def _refresh_trace_log(self) -> None:
        self.trace_list.delete(0, tk.END)
        for line in self.cpu.cycle_log[-100:]:
            self.trace_list.insert(tk.END, line)
        if self.cpu.cycle_log:
            self.trace_list.see(tk.END)

    def _refresh_memory_tab(self) -> None:
        self.ram_tree.delete(*self.ram_tree.get_children())
        source_map = self.assembly.source_map if self.assembly else {}
        for addr in range(RAM_SIZE):
            val = self.memory.ram[addr]
            asm_text = source_map.get(addr, "")
            tags = ()
            if addr == self.cpu.pc and not self.cpu.halted:
                tags = ("pc_row",)
            elif addr == self.cpu.mar and self.cpu.instruction_count > 0:
                tags = ("mar_row",)
            self.ram_tree.insert(
                "",
                tk.END,
                values=(f"{addr:03d}", f"0x{val & 0xFFFFFFFF:08X}", val, asm_text),
                tags=tags,
            )

        self.rom_tree.delete(*self.rom_tree.get_children())
        for addr in range(ROM_SIZE):
            val = self.memory.rom[addr]
            self.rom_tree.insert("", tk.END, values=(f"{addr:02d}", f"0x{val:04X}", val))

        self.mem_log_tree.delete(*self.mem_log_tree.get_children())
        for ev in self.memory.access_log[-80:]:
            cache_str = "-" if ev.cache_hit is None else ("HIT" if ev.cache_hit else "MISS")
            self.mem_log_tree.insert(
                "",
                tk.END,
                values=(ev.step, ev.operation, ev.region, f"{ev.address:03d}", ev.data, cache_str),
            )
        children = self.mem_log_tree.get_children()
        if children:
            self.mem_log_tree.see(children[-1])

    def _refresh_cache_tab(self) -> None:
        self.cache_tree.delete(*self.cache_tree.get_children())
        cache = self.memory.cache
        for idx, line in enumerate(cache.lines):
            data_str = f"0x{line.data & 0xFFFFFFFF:08X} ({line.data})" if line.valid else "-"
            self.cache_tree.insert(
                "",
                tk.END,
                values=(idx, "Yes" if line.valid else "No", line.tag if line.valid else "-", data_str),
            )
        self.cache_hits_var.set(str(cache.hits))
        self.cache_misses_var.set(str(cache.misses))
        self.cache_hit_rate_var.set(f"{cache.hit_rate * 100:.1f}%")
        self.cache_amat_var.set(f"{cache.average_memory_access_time:.2f} cycles")

    def _refresh_io_dma_tab(self, trace_to_show=None) -> None:
        s = self.io.sensor
        self.irq_status_var.set(
            f"IRQ Pending: {'YES' if s.interrupt_pending else 'No'} | Raised: {s.interrupts_raised} | Serviced: {s.interrupts_serviced}"
        )

        self.dma_cmp_tree.delete(*self.dma_cmp_tree.get_children())
        irq_res = self.io.last_irq_transfer
        dma_res = self.io.last_dma_transfer
        if irq_res:
            self.dma_cmp_tree.insert(
                "",
                tk.END,
                values=(irq_res.method, irq_res.words_transferred, irq_res.interrupts_raised, irq_res.cpu_instructions, "5 instrs per word"),
            )
        if dma_res:
            saving = ""
            if irq_res and irq_res.cpu_instructions > 0:
                pct = (1.0 - dma_res.cpu_instructions / irq_res.cpu_instructions) * 100.0
                saving = f"{pct:.1f}% fewer CPU instrs"
            else:
                saving = "Setup + 1 completion IRQ"
            self.dma_cmp_tree.insert(
                "",
                tk.END,
                values=(dma_res.method, dma_res.words_transferred, dma_res.interrupts_raised, dma_res.cpu_instructions, saving),
            )

        if trace_to_show is not None:
            self.dma_trace_list.delete(0, tk.END)
            for item in trace_to_show:
                self.dma_trace_list.insert(tk.END, item)

    def _refresh_pipeline_tab(self) -> None:
        sim = simulate_pipeline(self.cpu.execution_history)
        self.pipe_summary_var.set(
            f"Instructions: {len(sim.rows)} | Non-Pipelined: {sim.non_pipelined_cycles} cycles | "
            f"Pipelined: {sim.total_cycles} cycles | Stalls: {sim.stall_cycles} | Speedup: {sim.speedup:.2f}x"
        )

        self.pipe_tree.delete(*self.pipe_tree.get_children())
        if not sim.rows:
            self.pipe_tree["columns"] = ("instr",)
            self.pipe_tree.heading("instr", text="Instruction")
            self.pipe_tree.column("instr", width=220, anchor=tk.W)
            return

        num_cols = min(sim.total_cycles, 60)  # Keep wide traces responsive
        cols = ["instr"] + [f"C{c}" for c in range(1, num_cols + 1)]
        self.pipe_tree["columns"] = cols
        self.pipe_tree.heading("instr", text="Instruction")
        self.pipe_tree.column("instr", width=180, anchor=tk.W, stretch=False)
        for c in range(1, num_cols + 1):
            col_id = f"C{c}"
            self.pipe_tree.heading(col_id, text=col_id)
            self.pipe_tree.column(col_id, width=46, anchor=tk.CENTER, stretch=False)

        for row in sim.rows:
            vals = [row.instruction] + [row.stages.get(c, "") for c in range(1, num_cols + 1)]
            self.pipe_tree.insert("", tk.END, values=vals)


def launch_gui() -> None:
    """Create the Tk root window and start the simulator event loop."""
    root = tk.Tk()
    SimulatorGUI(root)
    root.mainloop()
