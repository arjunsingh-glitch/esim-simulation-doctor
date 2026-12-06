import math

import pytest

from helpers import linspace, raw_text, sine
from sim_doctor.health import check_plots, sine_fit
from sim_doctor.netlist import parse_netlist
from sim_doctor.rawfile import RawFileError, parse_raw

T = linspace(0, 5e-3, 1001)  # 5 periods of 1 kHz, 200 points/period

SINE_NET = """* amp
vcc vcc gnd dc 12
v1 in gnd sin(0 1 1k 0 0)
r1 in out 1k
r2 out gnd 1k
.tran 5e-06 5e-03 0e-03
.control
run
plot v(out)
.endc
"""


def run(net_text, columns):
    return check_plots(
        parse_netlist(net_text),
        parse_raw(raw_text("Transient Analysis", columns)),
    )


def codes(findings):
    return [f.code for f in findings]


def test_clean_linear_output_has_no_findings():
    found = run(
        SINE_NET,
        {"time": T, "v(in)": sine(T, 1e3), "v(out)": sine(T, 1e3, 0.5)},
    )
    assert found == []


def test_clipped_output_is_found_with_side():
    clipped = [min(v, 0.6) for v in sine(T, 1e3)]
    found = run(
        SINE_NET, {"time": T, "v(in)": sine(T, 1e3), "v(out)": clipped}
    )
    h04 = [f for f in found if f.code == "SD-H04"]
    assert (
        len(h04) == 1
        and "top" in h04[0].title
        and "bottom" not in h04[0].title
    )


def test_clipping_at_supply_rail_mentions_the_rail():
    out = [max(min(v, 11.9), 0.1) for v in sine(T, 1e3, 8, 6)]
    found = run(SINE_NET, {"time": T, "v(in)": sine(T, 1e3), "v(out)": out})
    h04 = [f for f in found if f.code == "SD-H04"][0]
    assert "12V supply rail" in h04.detail


def test_sine_fit_ignores_phase_and_uneven_time_points():
    # ngspice time points are not evenly spaced
    t = sorted(set(linspace(0, 5e-3, 700) + linspace(0, 5e-3, 333)))
    fit = sine_fit(
        t,
        (
            sine(t, 1e3, 2, 1)
            if False
            else [1 + 2 * math.cos(2 * math.pi * 1e3 * x + 0.7) for x in t]
        ),
        1e-3,
    )
    assert fit["amp"] == pytest.approx(2, rel=1e-3)
    assert fit["offset"] == pytest.approx(1, abs=1e-3)
    assert fit["distortion"] < 0.01


def test_output_stuck_at_zero():
    found = run(
        SINE_NET, {"time": T, "v(in)": sine(T, 1e3), "v(out)": [0.0] * len(T)}
    )
    assert "SD-H02" in codes(found)


def test_output_flat_while_input_moves():
    found = run(
        SINE_NET, {"time": T, "v(in)": sine(T, 1e3), "v(out)": [3.0] * len(T)}
    )
    assert "SD-H03" in codes(found)


def test_source_driven_node_is_never_dead():
    net = (
        SINE_NET.replace("plot v(out)", "plot v(out) v(z)") + "vz z gnd dc 0\n"
    )
    found = run(
        net,
        {
            "time": T,
            "v(in)": sine(T, 1e3),
            "v(out)": sine(T, 1e3, 0.5),
            "v(z)": [0.0] * len(T),
        },
    )
    assert found == []


def test_digital_node_at_logic_zero_is_fine():
    net = SINE_NET.replace("plot v(out)", "plot v(q)") + "a1 [in] [q] adc\n"
    found = run(
        net, {"time": T, "v(in)": sine(T, 1e3), "v(q)": [0.0] * len(T)}
    )
    assert "SD-H02" not in codes(found)


def test_nan_samples():
    out = sine(T, 1e3, 0.5)
    out[10] = float("nan")
    found = run(SINE_NET, {"time": T, "v(in)": sine(T, 1e3), "v(out)": out})
    assert "SD-H01" in codes(found)


def test_huge_node_voltage():
    found = run(
        SINE_NET,
        {"time": T, "v(in)": sine(T, 1e3), "v(out)": sine(T, 1e3, 5000)},
    )
    assert "SD-H05" in codes(found)


def test_huge_voltage_inside_a_vendor_model_is_ignored():
    found = run(
        SINE_NET,
        {
            "time": T,
            "v(in)": sine(T, 1e3),
            "v(out)": sine(T, 1e3, 0.5),
            "v(x1.17)": [-6e4] * len(T),
        },
    )
    assert "SD-H05" not in codes(found)


def test_large_supply_current():
    found = run(
        SINE_NET,
        {
            "time": T,
            "v(in)": sine(T, 1e3),
            "v(out)": sine(T, 1e3, 0.5),
            "i(vcc)": [-2.5] * len(T),
        },
    )
    h06 = [f for f in found if f.code == "SD-H06"]
    assert h06 and "2.5A" in h06[0].title


def test_too_few_stored_points_per_cycle():
    t = linspace(0, 5e-3, 40)  # 8 points per period
    found = run(
        SINE_NET,
        {"time": t, "v(in)": sine(t, 1e3), "v(out)": sine(t, 1e3, 0.5)},
    )
    assert "SD-H07" in codes(found)
    assert "SD-H04" not in codes(found)  # no clipping verdict on bad sampling


def test_ac_plot_with_zero_output():
    net = (
        "* f\nv1 in 0 sin(0 1 1k)\nr1 in out 1k\nc1 out 0 1n\n.ac dec 10 1"
        " 1meg\n.control\nrun\nplot v(out)\n.endc\n"
    )
    f = linspace(1, 1e6, 50)
    raw = raw_text(
        "AC Analysis",
        {"frequency": f, "v(in)": [0.0] * 50, "v(out)": [0.0] * 50},
        kinds={"frequency": "frequency"},
    )
    assert "SD-H02" in codes(check_plots(parse_netlist(net), parse_raw(raw)))


def test_rawfile_multiple_plots_and_truncation():
    a = raw_text("Operating Point", {"v(a)": [1.0]}, kinds={"v(a)": "voltage"})
    b = raw_text("Transient Analysis", {"time": [0, 1, 2], "v(a)": [1, 2, 3]})
    b = b.replace("No. Points: 3", "No. Points: 5")
    plots = parse_raw(a + b)
    assert [p.kind for p in plots] == ["op", "tran"]
    assert plots[1].notes and "5 points" in plots[1].notes[0]


def test_dc_sweep_is_not_taken_for_ac():
    # review: "characteristic" contains "ac"
    raw = raw_text(
        "DC transfer characteristic",
        {"v-sweep": [0, 1], "v(a)": [0, 1]},
        kinds={"v-sweep": "voltage"},
    )
    assert parse_raw(raw)[0].kind == "dc"


def test_msvc_nan_spelling_keeps_columns_aligned():
    raw = raw_text(
        "Transient Analysis", {"time": [0, 1, 2], "v(a)": [1, 7.5, 3]}
    )
    raw = raw.replace("7.500000000000000e+00", "-nan(ind)")
    plot = parse_raw(raw)[0]
    assert len(plot.data["v(a)"]) == len(plot.scale) == 3 and not plot.notes
    assert sum(plot.non_finite.values()) == 1


def test_rectifier_is_not_called_clipping():
    # review: a half-wave rectifier flattens by design
    net = SINE_NET.replace("r2 out gnd 1k", "d1 in out dmod\nr2 out gnd 1k")
    found = run(
        net,
        {
            "time": T,
            "v(in)": sine(T, 1e3),
            "v(out)": [max(v, 0) for v in sine(T, 1e3)],
        },
    )
    assert "SD-H04" not in codes(found)


def test_binary_rawfile_is_refused():
    with pytest.raises(RawFileError):
        parse_raw("Title: x\nVariables:\n\t0\ttime\ttime\nBinary:\n")


def test_huge_voltage_in_a_dc_sweep_is_only_a_note():
    net = "* bias\nv1 c 0 dc 12\ni1 b 0 dc 1m\nq1 c b 0 npn\n.dc v1 0 10 1\n"
    sweep = [0.0, 5.0, 10.0]
    raw = raw_text(
        "DC transfer characteristic",
        {"v(v-sweep)": sweep, "v(b)": [-2.5e9] * 3, "v(c)": sweep},
        kinds={"v(v-sweep)": "voltage"},
    )
    found = check_plots(parse_netlist(net), parse_raw(raw))
    h05 = [f for f in found if f.code == "SD-H05"]
    assert h05 and h05[0].severity == "info" and "DC sweep" in h05[0].title
