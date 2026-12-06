"""Run ngspice on eSim project folders the way eSim does, and keep the console.

    python tools/run_ngspice.py demos/*            # every demo project
    python tools/run_ngspice.py --ngspice PATH ...

eSim starts ``ngspice -b -r <name>.raw <name>.cir.out`` in the project
folder (ngspiceSimulation/NgspiceWidget.py). The console is saved as
``ngspice_console.log`` so the Doctor can read it like eSim's console.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys

DEFAULTS = [r"C:\FOSSEE\eSim\tools\ngspice\bin\ngspice_con.exe", "ngspice"]


def find_ngspice(explicit=None):
    for candidate in ([explicit] if explicit else []) + DEFAULTS:
        if candidate and (
            os.path.isfile(candidate) or shutil.which(candidate)
        ):
            return candidate
    sys.exit("ngspice not found; pass --ngspice PATH")


def run(project: str, ngspice: str) -> int:
    name = os.path.basename(os.path.normpath(project))
    netlist = name + ".cir.out"
    for stale in (
        "plot_data.raw",
        "plot_data_v.txt",
        "plot_data_i.txt",
        name + ".raw",
    ):
        try:
            os.remove(os.path.join(project, stale))
        except FileNotFoundError:
            pass
    proc = subprocess.run(
        [ngspice, "-b", "-r", name + ".raw", netlist],
        cwd=project,
        capture_output=True,
        text=True,
        timeout=300,
    )
    with open(
        os.path.join(project, "ngspice_console.log"),
        "w",
        encoding="utf-8",
        newline="\n",
    ) as log:
        log.write(proc.stdout + proc.stderr)
    return proc.returncode


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("projects", nargs="+")
    parser.add_argument("--ngspice")
    args = parser.parse_args()
    ngspice = find_ngspice(args.ngspice)
    for project in args.projects:
        if os.path.isdir(project):
            code = run(project, ngspice)
            print(
                f"{'ok    ' if code == 0 else 'FAILED'} exit={code}  {project}"
            )


if __name__ == "__main__":
    main()
