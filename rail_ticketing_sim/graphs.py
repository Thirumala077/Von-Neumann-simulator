"""Graph generator for Figures 3-6 (zero-dependency HTML/SVG + optional Matplotlib)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple


def _svg_bar_chart(title: str, items: List[Tuple[str, float]], y_label: str, y_min: float, y_max: float) -> str:
    w, h, pad_l, pad_r, pad_t, pad_b = 460, 260, 55, 20, 35, 45
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    span = max(1e-6, y_max - y_min)
    bar_w = plot_w / max(1, len(items)) * 0.55
    step = plot_w / max(1, len(items))

    bars = []
    # Y-axis min/max labels
    y_ticks = (
        f'<text x="{pad_l - 6}" y="{pad_t + 5}" font-size="10" text-anchor="end" fill="#475569">{y_max:.1f}</text>'
        f'<text x="{pad_l - 6}" y="{pad_t + plot_h}" font-size="10" text-anchor="end" fill="#475569">{y_min:.1f}</text>'
    )
    for i, (lbl, val) in enumerate(items):
        clamped = max(y_min, min(y_max, val))
        bh = ((clamped - y_min) / span) * plot_h
        x = pad_l + i * step + (step - bar_w) / 2
        y = pad_t + plot_h - bh
        bars.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" fill="#2563eb" rx="3"/>'
            f'<text x="{x + bar_w/2:.1f}" y="{y - 5:.1f}" font-size="11" text-anchor="middle" fill="#1e293b">{val:.2f}</text>'
            f'<text x="{x + bar_w/2:.1f}" y="{h - 18}" font-size="11" text-anchor="middle" fill="#334155">{lbl}</text>'
        )

    return f"""
    <svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" style="background:#fff;border:1px solid #d8dee6;border-radius:8px;">
      <text x="{w/2}" y="20" font-size="13" font-weight="bold" text-anchor="middle" fill="#0f172a">{title}</text>
      <line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t+plot_h}" stroke="#64748b"/>
      <line x1="{pad_l}" y1="{pad_t+plot_h}" x2="{w-pad_r}" y2="{pad_t+plot_h}" stroke="#64748b"/>
      <text x="14" y="{pad_t+plot_h/2}" font-size="11" text-anchor="middle" transform="rotate(-90 14,{pad_t+plot_h/2})" fill="#475569">{y_label}</text>
      {y_ticks}
      {''.join(bars)}
    </svg>"""


def _svg_line_chart(
    title: str,
    x_labels: List[str],
    series: List[Tuple[str, List[float], str]],
    y_label: str,
    y_min: float,
    y_max: float,
) -> str:
    w, h, pad_l, pad_r, pad_t, pad_b = 460, 260, 55, 20, 40, 45
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    span = max(1e-6, y_max - y_min)
    n = max(1, len(x_labels) - 1)

    lines_svg = [
        f'<text x="{pad_l - 6}" y="{pad_t + 5}" font-size="10" text-anchor="end" fill="#475569">{y_max:.1f}</text>',
        f'<text x="{pad_l - 6}" y="{pad_t + plot_h}" font-size="10" text-anchor="end" fill="#475569">{y_min:.1f}</text>',
    ]
    for s_idx, (name, vals, color) in enumerate(series):
        pts = []
        for i, val in enumerate(vals):
            x = pad_l + (i / n) * plot_w
            y = pad_t + plot_h - ((max(y_min, min(y_max, val)) - y_min) / span) * plot_h
            pts.append((x, y, val))
        poly = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts)
        lines_svg.append(f'<polyline fill="none" stroke="{color}" stroke-width="2.5" points="{poly}"/>')
        label_dy = -8 if s_idx % 2 == 0 else 15
        for x, y, val in pts:
            lines_svg.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{color}"/>'
                f'<text x="{x:.1f}" y="{y + label_dy:.1f}" font-size="10" text-anchor="middle" fill="{color}">{val:.2f}</text>'
            )

    x_ticks = "".join(
        f'<text x="{pad_l + (i / n) * plot_w:.1f}" y="{h - 18}" font-size="11" text-anchor="middle" fill="#334155">{lbl}</text>'
        for i, lbl in enumerate(x_labels)
    )
    legend = " ".join(
        f'<tspan fill="{color}" font-weight="bold">■ {name}  </tspan>' for name, _, color in series
    )

    return f"""
    <svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" style="background:#fff;border:1px solid #d8dee6;border-radius:8px;">
      <text x="{w/2}" y="18" font-size="13" font-weight="bold" text-anchor="middle" fill="#0f172a">{title}</text>
      <text x="{w/2}" y="33" font-size="11" text-anchor="middle">{legend}</text>
      <line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t+plot_h}" stroke="#64748b"/>
      <line x1="{pad_l}" y1="{pad_t+plot_h}" x2="{w-pad_r}" y2="{pad_t+plot_h}" stroke="#64748b"/>
      <text x="14" y="{pad_t+plot_h/2}" font-size="11" text-anchor="middle" transform="rotate(-90 14,{pad_t+plot_h/2})" fill="#475569">{y_label}</text>
      {x_ticks}
      {''.join(lines_svg)}
    </svg>"""


def _auto_range(values: List[float], pad_frac: float = 0.20) -> Tuple[float, float]:
    lo, hi = min(values), max(values)
    span = max(1.0, hi - lo)
    return max(0.0, lo - span * pad_frac), hi + span * pad_frac


def generate_html_graphs(experiments: Dict[str, object], output_path: Path) -> Path:
    """Write an HTML report containing Figures 3-6 as crisp SVG charts."""
    mapping = experiments["mapping"]
    block = experiments["block_size"]
    repl = experiments["replacement"]
    threads = experiments["threads"]

    m_min, m_max = _auto_range([v for _, v in mapping], pad_frac=0.5)
    fig3 = _svg_bar_chart("Figure 3: L1 Hit Ratio vs Cache Mapping", mapping, "L1 Hit Ratio (%)", m_min, min(100.0, m_max))

    b_min, b_max = _auto_range([v for _, v in block], pad_frac=0.3)
    fig4 = _svg_line_chart(
        "Figure 4: AMAT vs L1 Block Size",
        [b[0] for b in block],
        [("AMAT (cycles)", [b[1] for b in block], "#2563eb")],
        "AMAT (cycles)",
        b_min,
        b_max,
    )

    all_repl = [v for pol in repl.values() for _, v in pol]
    r_min, r_max = _auto_range(all_repl, pad_frac=0.25)
    fig5 = _svg_line_chart(
        "Figure 5: Replacement Policy vs L1 Size",
        [x[0] for x in repl["LRU"]],
        [
            ("LRU", [x[1] for x in repl["LRU"]], "#2563eb"),
            ("FIFO", [x[1] for x in repl["FIFO"]], "#16a34a"),
            ("Random", [x[1] for x in repl["RANDOM"]], "#dc2626"),
        ],
        "L1 Hit Ratio (%)",
        r_min,
        min(100.0, r_max),
    )

    fig6 = _svg_line_chart(
        "Figure 6: Speed-up vs Number of Threads",
        [f"{t[0]}T" for t in threads],
        [
            ("Ideal (Amdahl)", [t[1] for t in threads], "#64748b"),
            ("Simulated (Shared L2)", [t[2] for t in threads], "#2563eb"),
        ],
        "Speed-up",
        0.5,
        5.5,
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Indian Rail Ticketing Simulator — Experiment Graphs</title>
  <style>
    body {{ font-family: Segoe UI, sans-serif; background: #f4f6f9; margin: 20px; color: #0f172a; }}
    h1 {{ font-size: 20px; margin-bottom: 16px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(460px, 1fr)); gap: 16px; }}
  </style>
</head>
<body>
  <h1>Indian Rail Ticketing Server — Cache, Virtual Memory &amp; Parallelism Graphs</h1>
  <div class="grid">{fig3}{fig4}{fig5}{fig6}</div>
</body>
</html>"""
    output_path.write_text(html, encoding="utf-8")
    return output_path
