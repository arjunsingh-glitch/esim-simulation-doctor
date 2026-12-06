import json
import os
import time
from unittest import mock

from helpers import linspace, raw_text, sine, write_project
from sim_doctor import diagnose, explain, offline_explanation
from sim_doctor.console import check_console
from sim_doctor.explain import ask_ollama, build_prompt
from sim_doctor.findings import INFO, WARNING
from sim_doctor.report import find_netlist

NET = """* rc
v1 in gnd sin(0 1 1k 0 0)
r1 in out 1k
c1 out gnd 100n
.tran 100e-06 5e-03 0e-03
.control
run
plot v(out)
.endc
"""


# console ----------------------------------------------------------------


def test_benign_esim_lines_are_ignored():
    text = (
        "Note: No compatibility mode selected!\nWarning: command 'plot' is not"
        " available during batch simulation, ignored!\n[eSim] ngspice running"
        " (PID 4)\n"
    )
    assert check_console(text) == []


def test_warnings_on_successful_run_are_grouped():
    text = (
        "Warning: singular matrix:  check node mid\n"
        "Note: Starting dynamic gmin stepping\n"
        "Warning: Dynamic gmin stepping failed\n"
        "unrecognized parameter (vk) - ignored\n"
        "doAnalyses: TRAN:  Timestep too small; time = 1e-9\n"
    )
    found = {f.code: f for f in check_console(text)}
    assert set(found) == {"SD-C05", "SD-C02", "SD-C03", "SD-C01"}
    assert "check node mid" in found["SD-C05"].detail


# report -----------------------------------------------------------------


def test_project_netlist_is_found_by_folder_name(tmp_path):
    project = write_project(tmp_path, NET)
    assert find_netlist(str(project)).endswith("proj.cir.out")


def test_stale_results_are_not_judged(tmp_path):
    t = linspace(0, 5e-3, 200)
    project = write_project(
        tmp_path,
        NET,
        raw=raw_text("Transient Analysis", {"time": t, "v(out)": [0.0] * 200}),
    )
    old = time.time() - 3600
    os.utime(project / "plot_data.raw", (old, old))
    report = diagnose(str(project))
    assert not any(f.stage == "post-run" for f in report.findings)
    assert any("older than the netlist" in n for n in report.notes)
    report = diagnose(str(project), check_age=False)
    assert any(f.code == "SD-H02" for f in report.findings)


def test_missing_results_only_skip_post_run(tmp_path):
    report = diagnose(str(write_project(tmp_path, NET)))
    assert [f.code for f in report.findings] == ["SD-L06"]
    assert any("plot_data.raw" in n for n in report.notes)


def test_measured_sampling_replaces_requested_step_warning(tmp_path):
    t = linspace(0, 5e-3, 60)
    raw = raw_text(
        "Transient Analysis",
        {"time": t, "v(in)": sine(t, 1e3), "v(out)": sine(t, 1e3, 0.5)},
    )
    report = diagnose(str(write_project(tmp_path, NET, raw=raw)))
    codes = [f.code for f in report.findings]
    assert "SD-H07" in codes and "SD-L06" not in codes


def test_report_json_round_trip(tmp_path):
    report = diagnose(str(write_project(tmp_path, NET)))
    data = json.loads(json.dumps(report.to_dict()))
    assert data["healthy"] is False and data["findings"][0]["code"] == "SD-L06"


# explain ----------------------------------------------------------------


def test_offline_explanation_contains_facts_and_fix(tmp_path):
    report = diagnose(str(write_project(tmp_path, NET)))
    text = offline_explanation(report)
    assert "SD-L06" in text and "What to do" in text


def test_prompt_carries_findings_and_netlist(tmp_path):
    report = diagnose(str(write_project(tmp_path, NET)))
    prompt = build_prompt(report)
    assert "SD-L06" in prompt and "r1 in out 1k" in prompt


def test_prompt_is_short_and_puts_netlist_problems_first(tmp_path):
    """The assistant gives the model a 1024-token window: the prompt keeps
    only circuit lines, leaves notes out and lists likely causes first."""
    from sim_doctor.findings import Finding

    report = diagnose(str(write_project(tmp_path, NET)))
    report.findings = [
        Finding("SD-H06", WARNING, "huge current", "d", "s", "post-run"),
        Finding("SD-C02", INFO, "gmin stepping", "d", "s", "post-run"),
        Finding("SD-L10", WARNING, "1M is milli", "d", "s", "pre-run"),
    ]
    prompt = build_prompt(report)
    assert prompt.index("SD-L10") < prompt.index("SD-H06")
    assert "SD-C02" not in prompt
    assert ".control" not in prompt and "plot" not in prompt.lower()
    assert "r1 in out 1k" in prompt


def test_no_ollama_falls_back_to_offline_text(tmp_path):
    report = diagnose(str(write_project(tmp_path, NET)))
    assert ask_ollama(report, url="http://127.0.0.1:9", timeout=1) is None
    with mock.patch("sim_doctor.explain.ask_ollama", return_value=None):
        assert explain(report) == offline_explanation(report)


def test_ollama_answer_is_used(tmp_path):
    report = diagnose(str(write_project(tmp_path, NET)))
    body = json.dumps({"message": {"content": "Use a 20us step."}}).encode()
    response = mock.MagicMock()
    response.__enter__.return_value.read.return_value = body
    with mock.patch(
        "urllib.request.urlopen", return_value=response
    ) as urlopen:
        assert explain(report) == "Use a 20us step."
    sent = json.loads(urlopen.call_args[0][0].data)
    assert (
        sent["model"] == "qwen2.5:3b"
        and "SD-L06" in sent["messages"][1]["content"]
    )


def test_netlist_follows_proj_stem_not_folder_case(tmp_path):
    # eSim keys projects by a lower-cased canonical path on Windows; the
    # netlist is named after the .proj file. Subcircuit netlists sit beside it.
    project = tmp_path / "rc_filter"
    project.mkdir()
    (project / "RC_Filter.proj").write_text("")
    (project / "RC_Filter.cir.out").write_text(NET)
    (project / "lm741.cir.out").write_text("* sub\n")
    assert find_netlist(str(project)).endswith("RC_Filter.cir.out")


def test_no_guess_between_several_netlists(tmp_path):
    project = tmp_path / "p"
    project.mkdir()
    (project / "a.cir.out").write_text(NET)
    (project / "b.cir.out").write_text(NET)
    assert find_netlist(str(project)) is None
