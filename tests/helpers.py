"""Build small ASCII rawfiles in ngspice's format for tests."""

import math
from typing import Dict, List, Sequence


def raw_text(
    plotname: str,
    columns: Dict[str, Sequence[float]],
    kinds: Dict[str, str] = None,
    title: str = "* test",
) -> str:
    """columns: first entry is the scale (time/frequency)."""
    kinds = kinds or {}
    names = list(columns)
    n = len(columns[names[0]])
    lines = [
        f"Title: {title}",
        "Date: today",
        f"Plotname: {plotname}",
        "Flags: real",
        f"No. Variables: {len(names)}",
        f"No. Points: {n}",
        "Variables:",
    ]
    for i, name in enumerate(names):
        kind = kinds.get(name) or (
            "time"
            if i == 0
            else "current" if name.startswith("i(") else "voltage"
        )
        lines.append(f"\t{i}\t{name}\t{kind}")
    lines.append("Values:")
    for p in range(n):
        for i, name in enumerate(names):
            value = columns[name][p]
            text = "nan" if value != value else f"{value:.15e}"
            lines.append(f" {p}\t{text}" if i == 0 else f"\t{text}")
    return "\n".join(lines) + "\n"


def sine(
    times: List[float], freq: float, amp: float = 1.0, offset: float = 0.0
) -> List[float]:
    return [offset + amp * math.sin(2 * math.pi * freq * t) for t in times]


def linspace(start: float, stop: float, n: int) -> List[float]:
    return [start + (stop - start) * i / (n - 1) for i in range(n)]


def write_project(
    tmp_path, netlist: str, raw: str = None, console: str = None
):
    """Create <tmp>/proj/proj.cir.out (+ plot_data.raw); return the folder."""
    import os
    import time

    project = tmp_path / "proj"
    project.mkdir()
    (project / "proj.cir.out").write_text(netlist)
    if raw is not None:
        path = project / "plot_data.raw"
        path.write_text(raw)
        later = time.time() + 5
        os.utime(path, (later, later))
    if console is not None:
        (project / "ngspice_console.log").write_text(console)
    return project
