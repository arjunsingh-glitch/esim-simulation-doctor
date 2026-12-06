"""Run the Doctor over many eSim projects and print a tally.

    python tools/check_examples.py PROJECTS_LIST.txt [--root DIR] [--details]

The list holds one project folder per line (relative to --root). Each
project should already have been simulated (tools/run_ngspice.py), so that
plot_data.raw and ngspice_console.log exist.
"""

from __future__ import annotations

import argparse
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sim_doctor import diagnose  # noqa: E402


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("projects")
    parser.add_argument("--root", default=".")
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    with open(args.projects, encoding="utf-8") as handle:
        projects = [line.strip() for line in handle if line.strip()]
    tally = collections.Counter()
    flagged = 0
    for project in projects:
        path = os.path.join(args.root, project)
        log = os.path.join(path, "ngspice_console.log")
        console = (
            open(log, encoding="utf-8", errors="replace").read()
            if os.path.isfile(log)
            else None
        )
        try:
            report = diagnose(path, console_text=console)
        except Exception as exc:  # the point of this tool is to find these
            print(f"CRASH {project}: {exc!r}")
            continue
        codes = [f.code for f in report.findings]
        tally.update(codes)
        if codes:
            flagged += 1
            print(f"{project}: {', '.join(codes)}")
            if args.details:
                for f in report.findings:
                    print(f"    [{f.severity}] {f.code} {f.title}")
    print(f"\n{len(projects)} projects, {flagged} with findings")
    for code, n in sorted(tally.items()):
        print(f"  {code}: {n}")


if __name__ == "__main__":
    main()
