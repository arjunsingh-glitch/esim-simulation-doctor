from sim_doctor.lint import lint
from sim_doctor.netlist import parse_netlist


def codes(text):
    return [f.code for f in lint(parse_netlist(text))]


def find(text, code):
    return [f for f in lint(parse_netlist(text)) if f.code == code]


HEALTHY = """* rc
v1 in gnd sin(0 1 1k 0 0)
r1 in out 1k
c1 out gnd 100n
.tran 10e-06 5e-03 0e-03
.control
run
plot v(out)
.endc
.end
"""


def test_healthy_circuit_is_clean():
    assert codes(HEALTHY) == []


# SD-L01 ---------------------------------------------------------------


def test_node_between_two_capacitors_has_no_dc_path():
    f = find(
        "* t\nv1 in 0 dc 1\nc1 in mid 1u\nc2 mid out 1u\nr1 out 0 1k\n.op\n",
        "SD-L01",
    )
    assert (
        len(f) == 1
        and f[0].nodes == ["mid"]
        and f[0].fix_id == "add_leak_resistor"
    )


def test_current_source_only_node_has_no_dc_path():
    assert find("* t\ni1 0 a dc 1m\nc1 a 0 1n\n.op\n", "SD-L01")[0].nodes == [
        "a"
    ]


def test_mosfet_gate_only_on_capacitor_is_flagged():
    text = "* t\nvdd d 0 dc 5\nm1 d g 0 0 nm\nc1 g 0 1p\n.model nm nmos\n.op\n"
    assert find(text, "SD-L01")[0].nodes == ["g"]


def test_resistor_and_subcircuit_give_dc_paths():
    text = "* t\nv1 a 0 dc 1\nc1 a b 1u\nx1 b c 0 amp\nr1 c 0 1k\n.op\n"
    assert find(text, "SD-L01") == []


def test_xspice_bridge_nodes_are_not_flagged():
    assert find("* t\na1 [d1] [n1] dac\nc1 n1 0 1n\n.op\n", "SD-L01") == []


# SD-L02 ---------------------------------------------------------------


def test_parallel_voltage_sources():
    f = find("* t\nv1 a 0 dc 5\nv2 a 0 dc 3\nr1 a 0 1k\n.op\n", "SD-L02")
    assert len(f) == 1 and set(f[0].elements) == {"v1", "v2"}


def test_loop_through_inductor_is_found_with_all_members():
    f = find("* t\nv1 a 0 dc 5\nl1 a b 1m\nv2 b 0 dc 3.3\n.op\n", "SD-L02")
    assert set(f[0].elements) == {"v1", "l1", "v2"}


def test_series_sources_are_fine():
    assert (
        find("* t\nv1 a 0 dc 5\nv2 b a dc 3\nr1 b 0 1k\n.op\n", "SD-L02") == []
    )


def test_inductor_only_loop_is_not_a_source_loop():
    assert find("* t\nl1 a 0 1m\nl2 a 0 1m\nr1 a 0 1\n.op\n", "SD-L02") == []


# SD-L03 ---------------------------------------------------------------


def test_duplicate_reference():
    f = find("* t\nr1 a 0 1k\nr1 a b 2k\nv1 b 0 1\n.op\n", "SD-L03")
    assert len(f) == 1 and "2 times" in f[0].title


# SD-L04..L06 ----------------------------------------------------------


def test_unconfigured_transient():
    assert "SD-L04" in codes(
        "* t\nv1 a 0 dc 1\nr1 a 0 1k\n.tran 0e-00 0e-00 0e-00\n"
    )


def test_step_larger_than_stop():
    assert "SD-L04" in codes("* t\nv1 a 0 dc 1\nr1 a 0 1k\n.tran 1m 1u\n")


def test_stop_shorter_than_one_period():
    f = find(
        "* t\nv1 a 0 sin(0 1 50 0 0)\nr1 a 0 1k\n.tran 10u 5m\n", "SD-L05"
    )
    assert f and "50Hz" not in f[0].title and "20ms" in f[0].title


def test_coarse_step_for_sine():
    f = find(
        "* t\nv1 a 0 sin(0 1 10k 0 0)\nr1 a 0 1k\n.tran 40u 1m\n", "SD-L06"
    )
    # ngspice's max step is min(TSTEP, TSTOP/50) = 20us:
    # 5 points per 100us cycle
    assert f and "5.0 points" in f[0].title


def test_coarse_step_is_fine_for_pulses():
    # ngspice puts time points on pulse edges, so pulses are drawn exactly
    text = "* t\nv1 a 0 pulse(0 5 0 1u 1u 0.5m 1m)\nr1 a 0 1k\n.tran 1m 10m\n"
    assert find(text, "SD-L06") == []


def test_coarse_step_respects_tmax():
    # review: TMAX 10u gives 100 points per 1 kHz cycle, not 1
    assert (
        find(
            "* t\nv1 a 0 sin(0 1 1k)\nr1 a 0 1k\n.tran 1m 10m 0 10u\n",
            "SD-L06",
        )
        == []
    )


def test_one_shot_pulse_is_not_a_period():
    # review: a pulse with a period far beyond the run is a single step
    text = "* t\nv1 a 0 pulse(0 5 1m 1n 1n 1 2)\nr1 a 0 1k\n.tran 10u 10m\n"
    assert find(text, "SD-L05") == []


def test_source_across_inductor_is_fine_with_uic():
    text = "* t\nv1 a 0 sin(0 1 50)\nl1 a 0 1\n.tran 1m 100m 0 1m uic\n"
    assert find(text, "SD-L02") == []
    assert find(text.replace(" uic", ""), "SD-L02")


def test_bare_ac_keyword_means_magnitude_one():
    # review: ngspice's default AC magnitude is 1
    assert "SD-L07" not in codes(
        "* t\nv1 a 0 ac\nr1 a 0 1k\n.ac dec 10 1 1meg\n"
    )
    assert "SD-L07" not in codes(
        "* t\nv1 a 0 ac sin(0 1 1k)\nr1 a 0 1k\n.ac dec 10 1 1meg\n"
    )
    assert "SD-L07" in codes(
        "* t\nv1 a 0 ac 0\nr1 a 0 1k\n.ac dec 10 1 1meg\n"
    )


def test_first_line_is_the_title_even_without_star():
    assert codes("Rectifier test\nv1 a 0 dc 1\nr1 a 0 1k\n.op\n") == []


# SD-L07 / L08 ---------------------------------------------------------


def test_ac_without_ac_magnitude():
    assert "SD-L07" in codes(
        "* t\nv1 a 0 sin(0 1 1k)\nr1 a 0 1k\n.ac dec 10 1 1meg\n"
    )


def test_ac_with_magnitude_is_fine():
    assert "SD-L07" not in codes(
        "* t\nv1 a 0 ac 1\nr1 a 0 1k\n.ac dec 10 1 1meg\n"
    )


def test_ac_sweep_from_zero():
    assert "SD-L08" in codes(
        "* t\nv1 a 0 ac 1\nr1 a 0 1k\n.ac dec 10 0 1meg\n"
    )


# SD-L09 ---------------------------------------------------------------


def test_dc_sweep_of_missing_source():
    assert "SD-L09" in codes("* t\nv1 a 0 dc 1\nr1 a 0 1k\n.dc v9 0 5 0.1\n")
    assert "SD-L09" not in codes(
        "* t\nv1 a 0 dc 1\nr1 a 0 1k\n.dc v1 0 5 0.1\n"
    )


# SD-L10 ---------------------------------------------------------------


def test_megaohm_typed_as_m():
    f = find("* t\nv1 a 0 dc 1\nr1 a 0 1M\n.op\n", "SD-L10")
    assert f and "MEG" in f[0].suggestion


def test_meg_and_milliohm_shunt_values():
    assert find("* t\nv1 a 0 dc 1\nr1 a 0 1meg\n.op\n", "SD-L10") == []
    assert find("* t\nv1 a 0 dc 1\nr1 a 0 4.7k\n.op\n", "SD-L10") == []


def test_capacitor_in_farads():
    assert find("* t\nv1 a 0 dc 1\nr1 a b 1k\nc1 b 0 10\n.op\n", "SD-L10")
    assert (
        find("* t\nv1 a 0 dc 1\nr1 a b 1k\nc1 b 0 10u\n.op\n", "SD-L10") == []
    )


# SD-L11 ---------------------------------------------------------------


def test_plot_of_missing_node():
    text = HEALTHY.replace("plot v(out)", "plot v(vout)")
    f = find(text, "SD-L11")
    assert f and f[0].nodes == ["vout"]


def test_broken_check_does_not_hide_others(monkeypatch):
    import sim_doctor.lint as lint_mod

    def boom(net):
        raise RuntimeError("x")

    monkeypatch.setattr(
        lint_mod, "CHECKS", (boom, lint_mod.check_duplicate_names)
    )
    found = lint_mod.lint(parse_netlist("* t\nr1 a 0 1\nr1 a 0 1\n"))
    assert {f.code for f in found} == {"SD-X00", "SD-L03"}
