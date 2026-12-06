from sim_doctor.fixes import apply_fixes
from sim_doctor.lint import lint
from sim_doctor.netlist import parse_netlist


def fix(text):
    net = parse_netlist(text, path=None)
    result = apply_fixes(net, lint(net))
    return net, result


def test_retime_transient_from_source_period():
    net, result = fix(
        "* t\nv1 a 0 sin(0 1 10k 0 0)\nr1 a 0 1k\n.tran 40e-06 1e-03 0e-03\n"
    )
    fixed = parse_netlist(result.text)
    # step from the period; the user's 1 ms stop is longer than 5 periods: kept
    assert [a.args for a in fixed.analyses] == [["2u", "1m", "0e-03"]]
    assert [f.code for f in lint(fixed)] == []


def test_unconfigured_transient_gets_period_based_timing():
    _, result = fix(
        "* t\nv1 a 0 pulse(0 5 0 1u 1u 0.5m 1m)\nr1 a 0 1k\n.tran 0e-00 0e-00"
        " 0e-00\n"
    )
    assert (
        ".tran 10u 5m 0e-00" in result.text
    )  # stop = 5 periods, step = stop/500


def test_leak_resistor_is_added_before_analysis():
    text = (
        "* t\nv1 in 0 sin(0 1 1k)\nc1 in mid 1u\nc2 mid out 1u\nr1 out 0"
        " 1k\n.tran 10u 5m\n.end\n"
    )
    _, result = fix(text)
    lines = result.text.splitlines()
    assert lines.index("Rdoctor_mid mid 0 1G") < lines.index(".tran 10u 5m")
    assert not [
        f for f in lint(parse_netlist(result.text)) if f.code == "SD-L01"
    ]


def test_ac_magnitude_goes_on_the_signal_source():
    _, result = fix(
        "* t\nvcc v 0 dc 5\nv1 a 0 sin(0 1 1k)\nr1 a v 1k\n.ac dec 10 1 1meg\n"
    )
    assert "v1 a 0 ac 1 sin(0 1 1k)" in result.text
    assert "vcc v 0 dc 5\n" in result.text


def test_original_text_is_untouched_and_diff_is_shown():
    text = (
        "* t\nv1 a 0 sin(0 1 10k 0 0)\nr1 a 0 1k\n.tran 40e-06 1e-03 0e-03\n"
    )
    net, result = fix(text)
    assert net.lines == text.splitlines()
    assert (
        "-.tran 40e-06 1e-03 0e-03" in result.diff
        and "+.tran 2u 1m 0e-03" in result.diff
    )


def test_written_next_to_netlist(tmp_path):
    path = tmp_path / "rc.cir.out"
    path.write_text("* t\nv1 a 0 sin(0 1 10k)\nr1 a 0 1k\n.tran 40u 1m\n")
    net = parse_netlist(path.read_text(), path=str(path))
    result = apply_fixes(net, lint(net), write=True)
    assert result.path == str(tmp_path / "rc.doctor.cir.out")
    assert "40u" in path.read_text()  # original unchanged


def test_ac_fix_never_lands_in_a_comment_or_continuation():
    # review: appending to the line put 'ac 1' inside '; input', or inside sin(
    for text in (
        "* t\nv1 in 0 sin(0 1 1k) ; input\nr1 in 0 1k\n.ac dec 10 1 1meg\n",
        "* t\nv1 in 0 sin(0 1\n+ 1k)\nr1 in 0 1k\n.ac dec 10 1 1meg\n",
    ):
        _, result = fix(text)
        fixed = parse_netlist(result.text)
        assert fixed.by_name()["v1"].waveform.ac_mag == 1
        assert fixed.by_name()["v1"].waveform.params == [0, 1, 1000]
        assert lint(fixed) == []


def test_leak_resistor_never_goes_inside_a_subcircuit():
    text = (
        "* t\n.subckt buf a y\nr1 a y 1k\n.ends\n"
        "v1 in 0 dc 1\nc1 in mid 1u\nc2 mid out 1u\nr2 out 0 1k\n.op\n.end\n"
    )
    _, result = fix(text)
    lines = result.text.splitlines()
    assert lines.index("Rdoctor_mid mid 0 1G") > lines.index(".ends")
    assert not [
        f for f in lint(parse_netlist(result.text)) if f.code == "SD-L01"
    ]


def test_retime_keeps_tstart_tmax_and_uic():
    _, result = fix(
        "* t\nv1 a 0 sin(0 1 10k)\nr1 a 0 1k\n.tran 40u 1m 0 50u uic\n"
    )
    assert ".tran 2u 1m 0 50u uic" in result.text


def test_nothing_fixable_returns_none():
    assert fix("* t\nr1 a 0 1k\nr1 a 0 2k\nv1 a 0 1\n.op\n")[1] is None
