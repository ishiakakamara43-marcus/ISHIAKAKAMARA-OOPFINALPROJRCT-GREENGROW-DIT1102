"""Qt-free helpers for the charts: tidy axis scales, number formatting, exact percentages."""
from __future__ import annotations

import math


def nice_step(span: float, max_ticks: int) -> float:
    raw = span / max(1, max_ticks - 1)
    if raw <= 0:
        return 1.0
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if m * mag >= raw - 1e-12:
            return m * mag
    return 10 * mag


def nice_scale(lo: float, hi: float, max_ticks: int = 5, include_zero: bool = True) -> tuple[float, float, list[float]]:
    """Return (axis_lo, axis_hi, ticks) with round tick values that always cover [lo, hi]."""
    if include_zero:
        lo, hi = min(lo, 0.0), max(hi, 0.0)
    if hi - lo < 1e-12:
        hi = lo + 1.0
    step = nice_step(hi - lo, max_ticks)
    nlo = math.floor(lo / step + 1e-9) * step
    nhi = math.ceil(hi / step - 1e-9) * step
    n = int(round((nhi - nlo) / step))
    ticks = [round(nlo + i * step, 10) for i in range(n + 1)]
    return ticks[0], ticks[-1], ticks


def tick_step(ticks: list[float]) -> float:
    return (ticks[1] - ticks[0]) if len(ticks) > 1 else 1.0


def fmt_tick(v: float, step: float = 1.0) -> str:
    """Compact axis label: 0, 250, 1.5k, 2M ... (decimals only when the step needs them)."""
    a = abs(v)
    if a >= 1e6:
        return f"{round(v / 1e6, 2):g}M"
    if a >= 1e3:
        return f"{round(v / 1e3, 2):g}k"
    if abs(step - round(step)) < 1e-9:
        return f"{v:.0f}"
    decimals = next((d for d in (1, 2, 3) if abs(round(step, d) - step) < 1e-9), 3)
    return f"{v:.{decimals}f}"


def fmt_value(v: float) -> str:
    """Exact figure for labels/tooltips: thousands separators, decimals only if present."""
    if abs(v) >= 100 or float(v).is_integer():
        return f"{v:,.0f}"
    return f"{v:,.1f}" if abs(v) >= 10 else f"{v:,.2f}"


def fmt_bar(v: float) -> str:
    """Short label printed above a bar."""
    a = abs(v)
    if a >= 1e6:
        return f"{v / 1e6:.1f}M"
    if a >= 1e4:
        return f"{v / 1e3:.1f}k"
    return fmt_value(v)


def percentages(values: list[float]) -> list[int]:
    """Whole-number percentages that always add up to exactly 100 (largest-remainder method)."""
    total = sum(values)
    if total <= 0:
        return [0] * len(values)
    raw = [v / total * 100 for v in values]
    base = [int(math.floor(r)) for r in raw]
    short = 100 - sum(base)
    order = sorted(range(len(values)), key=lambda i: raw[i] - base[i], reverse=True)
    for i in order[:short]:
        base[i] += 1
    return base


def label_step(count: int, slot_w: float, label_w: float) -> int:
    """Show every n-th x label so neighbouring labels never touch."""
    if count <= 1 or slot_w <= 0:
        return 1
    return max(1, math.ceil((label_w + 6) / slot_w))


def fmt_compact(v: float) -> str:
    """Shortest readable figure (1.2k, 3M, 480) for places where space is tight."""
    a = abs(v)
    if a >= 1e6:
        return f"{v / 1e6:.1f}".rstrip("0").rstrip(".") + "M"
    if a >= 1e3:
        return f"{v / 1e3:.1f}".rstrip("0").rstrip(".") + "k"
    if a >= 10 or float(v).is_integer():
        return f"{v:.0f}"
    return f"{v:.1f}"


def flow_rows(widths: list[float], avail: float, gap: float, max_rows: int = 2) -> list[list[tuple[int, float]]]:
    """Pack legend chips left-to-right into at most `max_rows` rows no wider than `avail`.

    Returns rows of (item index, x offset). A chip wider than a whole row is placed alone (the caller
    elides its text); chips that still do not fit after the last row are left out.
    """
    rows: list[list[tuple[int, float]]] = [[]]
    x = 0.0
    for i, wd in enumerate(widths):
        if rows[-1] and x + wd > avail:
            if len(rows) >= max_rows:
                break
            rows.append([])
            x = 0.0
        rows[-1].append((i, x))
        x += wd + gap
    return rows
