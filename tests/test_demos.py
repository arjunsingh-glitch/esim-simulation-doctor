"""The demo projects were simulated with eSim's ngspice 45.2; their
plot_data.raw and console are committed, so these run without ngspice.

The fix round-trip tests re-simulate the Doctor's fixed netlist and need
ngspice; they are skipped when it is not installed.
"""

import os
import shutil
import sys

import pytest

from sim_doctor import diagnose
from sim_doctor.fixes import apply_fixes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMOS = os.path.join(ROOT, "demos")
sys.path.insert(0, os.path.join(ROOT, "tools"))

EXPECTED = {
    "01_healthy_rc_filter": set(),
    "02_ac_without_ac_source": {"SD-L07", "SD-H02"},
    "03_step_too_coarse": {"SD-H07"},
    "04_clipping_amplifier": {"SD-H04"},
    "05_megaohm_typo": {"SD-L10", "SD-H06", "SD-H03"},
    "06_floating_node": {"SD-L01", "SD-C05", "SD-C02"},
    "07_voltage_source_loop": {"SD-L02", "SD-C05", "SD-H06", "SD-C02"},
    "08_transient_not_set": {"SD-L04"},
}


def demo_report(name, path=None):
    path = path or os.path.join(DEMOS, name)
    log = os.path.join(path, "ngspice_console.log")
    console = (
        open(log, encoding="utf-8").read() if os.path.isfile(log) else None
    )
    return diagnose(path, console_text=console, check_age=False)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_demo_findings(name):
    assert {f.code for f in demo_report(name).findings} == EXPECTED[name]


def test_silent_failures_really_exit_zero():
    """The point of the tool: ngspice reported success for these."""
    for name in (
        "02_ac_without_ac_source",
        "04_clipping_amplifier",
        "06_floating_node",
        "07_voltage_source_loop",
    ):
        assert os.path.isfile(os.path.join(DEMOS, name, "plot_data.raw")), name


def _ngspice():
    from run_ngspice import DEFAULTS

    for candidate in DEFAULTS:
        if os.path.isfile(candidate) or shutil.which(candidate):
            return candidate
    return None


@pytest.mark.skipif(_ngspice() is None, reason="ngspice not installed")
@pytest.mark.parametrize(
    "name, gone",
    [
        ("02_ac_without_ac_source", {"SD-L07", "SD-H02"}),
        ("03_step_too_coarse", {"SD-H07", "SD-L06"}),
        ("06_floating_node", {"SD-L01", "SD-C05"}),
        ("08_transient_not_set", {"SD-L04"}),
    ],
)
def test_fix_really_resolves_the_problem(tmp_path, name, gone):
    from run_ngspice import run

    before = demo_report(name)
    result = apply_fixes(before.netlist, before.findings)
    project = tmp_path / name
    project.mkdir()
    (project / f"{name}.cir.out").write_text(result.text)
    assert run(str(project), _ngspice()) == 0
    after = demo_report(name, str(project))
    assert not ({f.code for f in after.findings} & gone)
    assert after.raw_path is not None
