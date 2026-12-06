import pytest

from sim_doctor.netlist import parse_netlist, parse_value, value_suffix


@pytest.mark.parametrize(
    "token, value",
    [
        ("1k", 1e3),
        ("4.7K", 4.7e3),
        ("1meg", 1e6),
        ("1MEG", 1e6),
        ("1M", 1e-3),
        ("10u", 10e-6),
        ("10uF", 10e-6),
        ("100n", 100e-9),
        ("2p", 2e-12),
        ("1e3", 1e3),
        ("0e-00", 0.0),
        ("-5", -5.0),
        (".5", 0.5),
        ("1mil", 25.4e-6),
        ("3", 3.0),
    ],
)
def test_spice_values(token, value):
    assert parse_value(token) == pytest.approx(value)


@pytest.mark.parametrize("token", ["bc547", "{rval}", "", "abc"])
def test_non_numbers_are_none(token):
    assert parse_value(token) is None


def test_suffix_as_written():
    assert value_suffix("1M") == "M"
    assert value_suffix("1meg") == "meg"
    assert value_suffix("47") == ""


NET = """* demo circuit
v1 in gnd sin(0 1 1k 0 0)
vcc vcc 0 dc 12
v3 a gnd pulse(0 5 0 1u 1u 0.5m 1m)
vac b gnd ac 1 dc 0
r1 in out
+ 1k
c1 out gnd 100n
q1 c b e bc547
q2 c b e sub bc547
.model bc547 npn(bf=200)
.subckt inner p q
rint p q 1k
.ends
x1 out vcc inner
a1 [in out ] y adc
.tran 10e-06 5e-03 0e-03
.control
run
if $?batchmode = 0
  plot v(out) v(in)
end
.endc
.end
"""


def test_parse_elements_and_sources():
    net = parse_netlist(NET)
    names = [e.name for e in net.elements]
    assert names == [
        "v1",
        "vcc",
        "v3",
        "vac",
        "r1",
        "c1",
        "q1",
        "q2",
        "x1",
        "a1",
    ]
    by = net.by_name()
    assert by["v1"].waveform.kind == "sin" and by[
        "v1"
    ].waveform.period == pytest.approx(1e-3)
    assert by["vcc"].waveform.dc == 12
    assert by["v3"].waveform.kind == "pulse" and by[
        "v3"
    ].waveform.period == pytest.approx(1e-3)
    assert by["vac"].waveform.ac_mag == 1
    assert by["r1"].value == "1k"  # '+' continuation joined
    assert by["q1"].nodes == ["c", "b", "e"]
    assert by["q2"].nodes == ["c", "b", "e", "sub"]
    assert by["x1"].nodes == ["out", "vcc"] and by["x1"].value == "inner"
    assert by["a1"].nodes == ["in", "out", "y"]
    assert "rint" not in by  # subckt body is not top level


def test_analyses_and_plot_nodes():
    net = parse_netlist(NET)
    assert [a.kind for a in net.analyses] == ["tran"]
    assert net.plot_nodes == ["out", "in"]
    assert net.title == "demo circuit"


def test_subcircuit_call_with_params_keyword():
    net = parse_netlist("* t\nx1 a b opamp params: g=2\n")
    assert (
        net.elements[0].nodes == ["a", "b"]
        and net.elements[0].value == "opamp"
    )


def test_control_block_analysis_is_seen():
    net = parse_netlist("* t\nr1 a 0 1k\n.control\ntran 1u 1m\n.endc\n")
    assert net.analyses[0].kind == "tran"
