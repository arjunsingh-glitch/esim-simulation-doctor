# eSim Simulation Doctor

**Catch the simulations that "succeed" but are wrong.**

eSim's AI Assistant explains a simulation that *fails*. But many broken
circuits never fail: ngspice exits with code 0, eSim says *"Simulation
completed successfully"*, the plot opens, and the curves are wrong. The
Simulation Doctor checks every successful run, and every netlist before it
runs, for these silent failures. It explains them through the local LLM
the AI Assistant already uses, and it can write a safe fixed netlist.

It runs fully offline and has no dependencies outside the Python standard
library. It is built to plug into the eSim AI Assistant from PR #649.

## What it catches

All eight demo circuits in [`demos/`](demos) were simulated with eSim's own
ngspice 45.2. **Seven of the eight exited with code 0**, so eSim reported
success for all seven:

| Demo | ngspice | What the user sees | Simulation Doctor |
|---|---|---|---|
| 01 healthy RC filter | exit 0 | correct plot | *no findings* |
| 02 Bode plot, source without `ac 1` | **exit 0** | empty AC plot | SD-L07 no AC magnitude; SD-H02 output is 0 |
| 03 10 kHz sine, 40 µs step | **exit 0** | jagged waveform, wrong peaks | SD-H07 only 8.6 points per cycle |
| 04 CE amplifier driven too hard | **exit 0** | flattened waveform | SD-H04 28 % distortion, flattened at the bottom (1.21 V) |
| 05 bias resistor typed `1M` | **exit 0** | output stuck at 18 mV | SD-L10 `1M` = 1 mΩ; SD-H06 supply delivers 10.9 kA; SD-H03 output does not respond |
| 06 two series coupling capacitors | **exit 0** | plausible-looking plot | SD-L01 node `mid` has no DC path; SD-C05 ngspice "singular matrix" warning |
| 07 two supplies in a loop through an inductor | **exit 0** | a plot | SD-L02 loop v2 → l1 → v1; SD-H06 1.72 A |
| 08 analysis tab left at defaults | exit 1 | an error | SD-L04 `.tran 0 0 0` not configured, with the fix |

## The checks

**Before the run (netlist):**

| Code | Check |
|---|---|
| SD-L01 | Node with no DC path to ground (only capacitors, current sources or MOSFET gates) |
| SD-L02 | Loop of voltage sources and inductors, of any length |
| SD-L03 | Same component name used twice (schematic not re-annotated) |
| SD-L04 | Transient analysis not configured (`.tran 0 0 0`) or step > stop |
| SD-L05 | Stop time shorter than one period of the input |
| SD-L06 | Step too coarse for the sine input (< 20 points per cycle) |
| SD-L07 | AC analysis while no source has an AC magnitude, so the result is all zero |
| SD-L08 | Invalid AC sweep (log sweep from 0 Hz) |
| SD-L09 | DC sweep of a source that does not exist |
| SD-L10 | Typo-like values: `1M` (milli) where mega was meant; a capacitor in farads |
| SD-L11 | Plotted node that no longer exists |

**After a "successful" run (`plot_data.raw` + console):**

| Code | Check |
|---|---|
| SD-H01 | NaN / Inf in the results |
| SD-H02 | Plotted output exactly 0 for the whole run |
| SD-H03 | Output does not move while the input does |
| SD-H04 | Clipping / saturation: sine-fit distortion with the flattened side and the rail |
| SD-H05 | Node voltages far beyond every source |
| SD-H06 | A DC supply delivering amperes (a short, or a missing `k`) |
| SD-H07 | Too few stored points per cycle of the input |
| SD-C01…C06 | Warnings ngspice recovered from: timestep too small, gmin/source stepping, ignored model parameters, numerical trouble |

The post-run checks use the netlist to judge the results. The nodes in
`plot v(...)` lines are what the user cares about. Source values and
periods say what the circuit should do. So the checks do not guess from
node names. Nodes driven directly by a source, digital (XSPICE) nodes and
nodes inside vendor models are never reported as "dead".

**How clipping is detected (SD-H04):** a pure sine at the input frequency
is fitted to the settled part of the output, using the whole periods in
the second half of the run, resampled because ngspice's time points are
not evenly spaced. A linear stage is explained almost perfectly: the clean
RC demo leaves 0.01 % unexplained. A clipping stage leaves a large
remainder: 28 % for demo 04. The side whose peaks fall short of the fit is
the side that is flattened.

**What it deliberately does not check:** missing ground, missing
`.include` files, missing models/subcircuits and missing analysis cards
are already handled by `netlist_analysis.py` in PR #586. Failed runs are
explained by `debug_error()` from PR #649.

## Tested on all of eSim's example projects

All 57 example projects in eSim's `Examples/` folder were simulated with
ngspice 45.2 and checked
([how](docs/EXAMPLES_REPORT.md)):

* **No false alarms** on the circuits themselves: the only warnings are
  the library findings below.
* 7 projects show **SD-C03**, a real finding. ngspice silently drops
  parameters from models shipped with eSim: PSpice-only JFET parameters in
  `NJF.lib` (`alpha`, `isr`, `nr`, `vk`), `ibvl`/`nbvl` in
  `PowerDiode.lib`, and a stray `+` continuation in the CMOS models.
* *Info* notes only, which never open the assistant: 3 op-amp projects
  needed gmin stepping, and in 2 BJT examples a current source drives the
  base to gigavolts during part of the DC sweep.

## Use it

```
python -m sim_doctor path/to/eSim/project               # check netlist + last results
python -m sim_doctor path/to/project --console ngspice_console.log
python -m sim_doctor path/to/project --ai               # explanation by local Ollama (qwen2.5:3b)
python -m sim_doctor path/to/project --fix              # write <name>.doctor.cir.out + diff
python -m sim_doctor path/to/project --json             # machine-readable report
```

Exit code: 0 healthy, 1 warnings, 2 errors.

```python
from sim_doctor import diagnose, explain
report = diagnose(project_dir, console_text=console)
print(explain(report))      # uses Ollama if it is running, plain text otherwise
```

### Safe fixes

`--fix` never edits the user's netlist. It writes
`<name>.doctor.cir.out` next to it and shows a unified diff. Only fixes
that cannot make a correct circuit worse are offered:

* re-time `.tran`: step = fastest input period / 50, stop = 5 × slowest period
* add `Rdoctor_<node> <node> 0 1G` for a node with no DC path
* add `ac 1` to the input source

`tests/test_demos.py` re-simulates the fixed netlists with real ngspice and
checks that the problem is gone.

## Inside eSim

[`integration/esim-pr649-simulation-doctor.patch`](integration) adds the
Doctor to the AI Assistant of PR #649, which is where the assistant joins
eSim 2.6. It has 233 added lines in 4 eSim files and changes no existing
line. See [docs/INTEGRATION.md](docs/INTEGRATION.md).

* **After every successful run** the checks run in a background thread. A
  healthy run is silent. With problems, the AI Assistant opens a new chat
  session with a findings card and then streams the model's explanation
  through the assistant's existing Ollama worker. The user's own
  conversation is saved first and never overwritten. A reply still
  streaming is never interrupted: the report waits for it to finish.
* **Right-click a project or netlist** and choose *Check Simulation
  Health*, to check before simulating.
* NgspiceWidget keeps a successful run's console as `ngspice_console.log`,
  the counterpart of #649's `ngspice_error.log` for failed runs.

The patch applies cleanly on top of #649 and of #654. With it applied,
#649's own test suite still passes (280 tests), plus 23 new integration
tests.

## Tests

```
python -m pytest            # 110 tests; the fix round-trips need ngspice
python tools/run_ngspice.py demos/*                   # re-simulate the demos
python tools/check_examples.py list.txt --root eSim/Examples --details
python -m flake8 sim_doctor tools tests               # 0 problems
```

The code follows eSim's `CONTRIBUTING.md`: PEP 8, lines of at most 79
characters, and docstrings on every public function and class. The lines
the patch adds to eSim's files pass `flake8` too.

## Limits

* Post-run checks read the ASCII `plot_data.raw` that eSim 2.6 writes
  after every run (`set filetype=ascii` / `write plot_data.raw` in
  `KicadtoNgspice.py`). The older chatbot branch does not write it there,
  so only the netlist and console checks run on that branch.
* The clipping check applies when the input is a single sine. With pulse
  inputs, or several tones, it stays silent rather than guess.
* Thresholds (20 points per cycle, 5 % distortion, 1 A supply current, ×100
  voltage) were chosen on the demos and checked against the 57 examples.
  They are constants at the top of `health.py` and `lint.py`.
