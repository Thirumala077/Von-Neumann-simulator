"""Tkinter Desktop GUI Application for the Indian Rail Ticketing Memory & I/O Simulator."""

from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser

from cache import CacheConfig, CacheConfigError
from floating_point import InvalidFeeInputError, calculate_fees
from graphs import generate_html_graphs
from io_models import compare_io_techniques
from parallel_engine import run_experiments, run_simulation
from virtual_memory import VMConfig
from workload import WorkloadConfig


OUTPUT_DIR = Path(__file__).resolve().parent


class RailSimulatorApp:
    """Desktop GUI for configuring and running the Indian Rail Ticketing Simulator."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Indian Rail Ticketing Server — Cache, Virtual Memory & I/O Simulator")
        self.root.geometry("1220x780")
        self.root.minsize(980, 650)

        style = ttk.Style()
        if "clam" in style.theme_names():
            style.theme_use("clam")

        self._build_ui()
        self.run_sim()
        self.run_fee()
        self.run_io()

    def _build_ui(self) -> None:
        header = ttk.Frame(self.root, padding=(10, 8))
        header.pack(fill=tk.X)
        ttk.Label(
            header,
            text="Indian Rail Ticketing Server — Cache-Memory Hierarchy & I/O Simulator",
            font=("Segoe UI", 13, "bold"),
        ).pack(side=tk.LEFT)
        ttk.Button(header, text="Run Simulation", command=self.run_sim).pack(side=tk.RIGHT, padx=4)

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 6))

        self._build_sim_tab()
        self._build_fee_tab()
        self._build_io_tab()

        self.status_var = tk.StringVar(value="Ready.")
        ttk.Label(self.root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W, padding=(8, 3)).pack(
            fill=tk.X, side=tk.BOTTOM
        )

    def _build_sim_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab, text="1. Cache, VM & Workload Simulation")

        left = ttk.Frame(tab)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))

        # Cache Config
        cbox = ttk.LabelFrame(left, text="L1 Cache Configuration", padding=8)
        cbox.pack(fill=tk.X, pady=(0, 8))

        self.l1_size_var = tk.StringVar(value="16")
        self.l1_block_var = tk.StringVar(value="32")
        self.l1_assoc_var = tk.StringVar(value="4")
        self.l1_repl_var = tk.StringVar(value="LRU")
        self.l1_write_var = tk.StringVar(value="write-back")

        self._combo(cbox, "Size (KB):", self.l1_size_var, ["8", "16", "32", "64"], 0)
        self._combo(cbox, "Block Size (B):", self.l1_block_var, ["16", "32", "64", "128"], 1)
        self._combo(cbox, "Associativity:", self.l1_assoc_var, ["1", "2", "4", "8", "512"], 2)
        self._combo(cbox, "Replacement:", self.l1_repl_var, ["LRU", "FIFO", "RANDOM"], 3)
        self._combo(cbox, "Write Policy:", self.l1_write_var, ["write-back", "write-through"], 4)

        # VM Config
        vbox = ttk.LabelFrame(left, text="Virtual Memory & TLB", padding=8)
        vbox.pack(fill=tk.X, pady=(0, 8))

        self.vm_page_var = tk.StringVar(value="4096")
        self.vm_frames_var = tk.StringVar(value="64")
        self.vm_tlb_var = tk.StringVar(value="16")
        self.vm_repl_var = tk.StringVar(value="LRU")

        self._combo(vbox, "Page Size (B):", self.vm_page_var, ["1024", "2048", "4096", "8192"], 0)
        self._combo(vbox, "Frames:", self.vm_frames_var, ["16", "32", "64", "128"], 1)
        self._combo(vbox, "TLB Entries:", self.vm_tlb_var, ["8", "16", "32", "64"], 2)
        self._combo(vbox, "Page Repl.:", self.vm_repl_var, ["LRU", "FIFO"], 3)

        # Workload Config
        wbox = ttk.LabelFrame(left, text="Booking Workload", padding=8)
        wbox.pack(fill=tk.X)

        self.wl_mode_var = tk.StringVar(value="peak")
        self.wl_len_var = tk.StringVar(value="50000")
        self.wl_threads_var = tk.StringVar(value="1")

        self._combo(wbox, "Window:", self.wl_mode_var, ["peak", "normal"], 0)
        self._combo(wbox, "Accesses:", self.wl_len_var, ["10000", "50000", "100000", "200000"], 1)
        self._combo(wbox, "Threads:", self.wl_threads_var, ["1", "2", "4", "8"], 2)

        ttk.Button(left, text="Run Simulation", command=self.run_sim).pack(fill=tk.X, pady=10)

        # Right Results
        right = ttk.LabelFrame(tab, text="Simulation Performance Metrics", padding=10)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.sim_tree = ttk.Treeview(right, columns=("metric", "value"), show="headings", height=14)
        self.sim_tree.heading("metric", text="Performance Metric")
        self.sim_tree.heading("value", text="Measured Value")
        self.sim_tree.column("metric", width=280, anchor=tk.W)
        self.sim_tree.column("value", width=240, anchor=tk.CENTER)
        self.sim_tree.pack(fill=tk.BOTH, expand=True)

    def _build_fee_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab, text="2. IEEE 754 Fee Processing")

        top = ttk.LabelFrame(tab, text="Fare Parameters", padding=8)
        top.pack(fill=tk.X, pady=(0, 8))

        self.fare_var = tk.StringVar(value="1245.50")
        self.gst_var = tk.StringVar(value="0.05")
        self.tatkal_var = tk.StringVar(value="0.30")
        self.cancel_var = tk.StringVar(value="0.25")

        for col, (lbl, var) in enumerate(
            [
                ("Base Fare (Rs):", self.fare_var),
                ("GST Rate:", self.gst_var),
                ("Tatkal Rate:", self.tatkal_var),
                ("Cancel Rate:", self.cancel_var),
            ]
        ):
            ttk.Label(top, text=lbl).grid(row=0, column=col * 2, padx=4, pady=4)
            ttk.Entry(top, textvariable=var, width=10).grid(row=0, column=col * 2 + 1, padx=(0, 10), pady=4)

        ttk.Button(top, text="Calculate Fees", command=self.run_fee).grid(row=0, column=8, padx=6)

        self.fee_tree = ttk.Treeview(
            tab, columns=("comp", "fp32", "exact", "err", "bits"), show="headings", height=10
        )
        for col, title, w in [
            ("comp", "Fee Component", 250),
            ("fp32", "IEEE 754 Single (FP32)", 160),
            ("exact", "Exact Decimal", 140),
            ("err", "Absolute Error", 120),
            ("bits", "IEEE 754 (S | Exp | Frac)", 210),
        ]:
            self.fee_tree.heading(col, text=title)
            self.fee_tree.column(col, width=w, anchor=tk.W if col == "comp" else tk.CENTER)
        self.fee_tree.pack(fill=tk.BOTH, expand=True)

    def _build_io_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab, text="3. I/O Interfacing (PIO vs IRQ vs DMA)")

        top = ttk.Frame(tab)
        top.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(top, text="Block Size (32-bit words, 1024 = 4 KB):").pack(side=tk.LEFT, padx=(0, 6))
        self.io_words_var = tk.StringVar(value="1024")
        ttk.Entry(top, textvariable=self.io_words_var, width=10).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(top, text="Compare I/O Techniques", command=self.run_io).pack(side=tk.LEFT)

        self.io_tree = ttk.Treeview(
            tab, columns=("tech", "words", "total", "cpu", "saved", "desc"), show="headings", height=8
        )
        for col, title, w in [
            ("tech", "I/O Technique", 190),
            ("words", "Words", 70),
            ("total", "Total Cycles", 100),
            ("cpu", "CPU Cycles", 100),
            ("saved", "CPU Saved", 90),
            ("desc", "Mechanism", 300),
        ]:
            self.io_tree.heading(col, text=title)
            self.io_tree.column(col, width=w, anchor=tk.W if col in ("tech", "desc") else tk.CENTER)
        self.io_tree.pack(fill=tk.BOTH, expand=True)

    def _build_graphs_tab(self) -> None:
        tab = ttk.Frame(self.notebook, padding=10)
        self.notebook.add(tab, text="4. Experiment Graphs (Figures 3-6)")

        bar = ttk.Frame(tab)
        bar.pack(fill=tk.X, pady=(0, 8))
        ttk.Button(bar, text="Run All Benchmark Experiments (Fig 3-6)", command=self.run_graphs_in_app).pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text="Open Full Browser Report (results_dashboard.html)", command=self.open_graphs).pack(side=tk.LEFT, padx=4)

        self.graph_canvas = tk.Canvas(tab, bg="#ffffff", highlightthickness=1, highlightbackground="#d0d7de")
        self.graph_canvas.pack(fill=tk.BOTH, expand=True)

    def _combo(self, parent: ttk.Widget, label: str, var: tk.StringVar, values: list[str], row: int) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky=tk.W, padx=4, pady=3)
        ttk.Combobox(parent, textvariable=var, values=values, width=14).grid(row=row, column=1, sticky=tk.EW, padx=4, pady=3)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def run_sim(self) -> None:
        try:
            l1 = CacheConfig(
                size_bytes=int(self.l1_size_var.get()) * 1024,
                block_size=int(self.l1_block_var.get()),
                associativity=int(self.l1_assoc_var.get()),
                replacement=self.l1_repl_var.get(),
                write_policy=self.l1_write_var.get(),
            )
            l1.validate()
            l2 = CacheConfig(size_bytes=256 * 1024, block_size=64, associativity=8, replacement="LRU")
            vm = VMConfig(
                page_size_bytes=int(self.vm_page_var.get()),
                num_frames=int(self.vm_frames_var.get()),
                tlb_entries=int(self.vm_tlb_var.get()),
                page_replacement=self.vm_repl_var.get(),
            )
            vm.validate()
            wl = WorkloadConfig(
                mode=self.wl_mode_var.get(),
                trace_length=int(self.wl_len_var.get()),
                num_threads=int(self.wl_threads_var.get()),
                seed=42,
            )
            res = run_simulation(wl, l1, l2, vm)
        except (ValueError, CacheConfigError) as exc:
            messagebox.showerror("Configuration Error", str(exc))
            return

        self.sim_tree.delete(*self.sim_tree.get_children())
        rows = [
            ("Workload Mode", f"{wl.mode.upper()} ({res.trace_length:,} accesses, {res.num_threads} thread(s))"),
            ("L1 Hit Ratio", f"{res.l1_hit_rate * 100:.2f}%"),
            ("L1 Miss Ratio", f"{res.l1_miss_rate * 100:.2f}%"),
            ("L2 Hit Ratio", f"{res.l2_hit_rate * 100:.2f}%"),
            ("L2 Miss Ratio", f"{res.l2_miss_rate * 100:.2f}%"),
            ("Average Memory Access Time (AMAT)", f"{res.amat:.2f} cycles"),
            ("Cycles Per Instruction (CPI)", f"{res.cpi:.2f}"),
            ("Total Execution Cycles", f"{res.total_cycles:,.0f}"),
            ("TLB Hit Rate", f"{res.tlb_hit_rate * 100:.2f}%"),
            ("Page-Fault Rate", f"{res.page_fault_rate * 100:.4f}%"),
            ("Virtual Memory EAT", f"{res.eat:.2f} cycles"),
            ("Throughput", f"{res.throughput_per_mcycle:.2f} bookings / Mcycle"),
        ]
        for k, v in rows:
            self.sim_tree.insert("", tk.END, values=(k, v))
        self.status_var.set(f"Simulation complete: L1 Hit={res.l1_hit_rate*100:.2f}%, AMAT={res.amat:.2f} cycles, CPI={res.cpi:.2f}")

    def run_fee(self) -> None:
        try:
            report = calculate_fees(self.fare_var.get(), self.gst_var.get(), self.tatkal_var.get(), self.cancel_var.get())
        except (InvalidFeeInputError, OverflowError) as exc:
            messagebox.showerror("Fee Input Error", str(exc))
            return
        self.fee_tree.delete(*self.fee_tree.get_children())
        for c in report.components:
            self.fee_tree.insert(
                "",
                tk.END,
                values=(
                    c.name,
                    f"{c.fp32_value:.7f}",
                    str(c.exact_decimal),
                    f"{c.absolute_error:.2e}",
                    f"S={c.sign} | E={c.exponent} | F=0x{c.fraction:06X}",
                ),
            )

    def run_io(self) -> None:
        try:
            words = int(self.io_words_var.get())
            rows = compare_io_techniques(words)
        except ValueError as exc:
            messagebox.showerror("I/O Input Error", str(exc))
            return
        self.io_tree.delete(*self.io_tree.get_children())
        for r in rows:
            self.io_tree.insert(
                "",
                tk.END,
                values=(r.technique, r.block_words, r.total_transfer_cycles, r.cpu_cycles_consumed, f"{r.cpu_saved_pct:.2f}%", r.description),
            )

    def run_graphs_in_app(self) -> None:
        exps = run_experiments(trace_length=25_000)
        self._draw_charts(exps)
        self.status_var.set("Benchmark experiments complete (Figures 3-6 rendered).")

    def open_graphs(self) -> None:
        exps = run_experiments(trace_length=25_000)
        self._draw_charts(exps)
        out = generate_html_graphs(exps, OUTPUT_DIR / "results_dashboard.html")
        webbrowser.open(out.as_uri())
        self.status_var.set(f"Opened {out.name} in browser.")

    def _draw_charts(self, exps: dict) -> None:
        c = self.graph_canvas
        c.delete("all")
        w = max(800, c.winfo_width())
        h = max(500, c.winfo_height())
        half_w, half_h = w // 2, h // 2

        m_vals = [v for _, v in exps["mapping"]]
        self._draw_bar(c, 20, 15, half_w - 30, half_h - 25, "Fig 3: L1 Hit Ratio (%) vs Mapping", exps["mapping"], max(0, min(m_vals) - 5), min(100, max(m_vals) + 3))
        b_vals = [v for _, v in exps["block_size"]]
        self._draw_bar(c, half_w + 10, 15, half_w - 30, half_h - 25, "Fig 4: AMAT (cycles) vs Block Size", exps["block_size"], 0, max(b_vals) * 1.2)
        lru_items = exps["replacement"]["LRU"]
        r_vals = [v for _, v in lru_items]
        self._draw_bar(c, 20, half_h + 10, half_w - 30, half_h - 25, "Fig 5: LRU L1 Hit Ratio (%) vs Size", lru_items, max(0, min(r_vals) - 5), min(100, max(r_vals) + 3))
        thr_items = [(f"{n}T", spd) for n, _, spd in exps["threads"]]
        self._draw_bar(c, half_w + 10, half_h + 10, half_w - 30, half_h - 25, "Fig 6: Simulated Speed-up vs Threads", thr_items, 0, 5.5)

    def _draw_bar(self, c: tk.Canvas, x0: int, y0: int, bw: int, bh: int, title: str, items: list, ymin: float, ymax: float) -> None:
        c.create_rectangle(x0, y0, x0 + bw, y0 + bh, outline="#cbd5e1")
        c.create_text(x0 + bw // 2, y0 + 14, text=title, font=("Segoe UI", 10, "bold"), fill="#0f172a")
        px0, py0, px1, py1 = x0 + 40, y0 + 32, x0 + bw - 15, y0 + bh - 28
        c.create_line(px0, py0, px0, py1, fill="#64748b")
        c.create_line(px0, py1, px1, py1, fill="#64748b")
        span = max(1e-6, ymax - ymin)
        step = (px1 - px0) / max(1, len(items))
        bar_w = step * 0.55
        for i, (lbl, val) in enumerate(items):
            clamped = max(ymin, min(ymax, val))
            h_bar = ((clamped - ymin) / span) * (py1 - py0)
            bx = px0 + i * step + (step - bar_w) / 2
            by = py1 - h_bar
            c.create_rectangle(bx, by, bx + bar_w, py1, fill="#2563eb", outline="")
            c.create_text(bx + bar_w / 2, by - 8, text=f"{val:.2f}", font=("Consolas", 8), fill="#1e293b")
            c.create_text(bx + bar_w / 2, py1 + 12, text=lbl, font=("Segoe UI", 8), fill="#334155")


def launch_app() -> None:
    root = tk.Tk()
    RailSimulatorApp(root)
    root.mainloop()


if __name__ == "__main__":
    launch_app()
