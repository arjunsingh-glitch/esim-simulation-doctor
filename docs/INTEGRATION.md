# Integrating the Simulation Doctor into eSim

The patch `integration/esim-pr649-simulation-doctor.patch` targets the AI
Assistant integration of PR #649 (commit `cb800ed6`, "Integrate the AI
Assistant into eSim 2.6"). It follows the pattern that PR uses for failed
runs, so the two paths work the same way:

| | Failed run (PR #649) | Successful run (this patch) |
|---|---|---|
| NgspiceWidget keeps | `ngspice_error.log` | `ngspice_console.log` |
| cleared when | a run starts | a run starts |
| Application calls | `_explain_simulation_error()` | `_check_simulation_health()` |
| AI Assistant method | `debug_error(log)` | `review_simulation(project)` |
| shown | always | only when problems are found |

## Apply

```
git fetch origin pull/649/head:pr-649
git checkout pr-649
git apply /path/to/esim-pr649-simulation-doctor.patch
cd src && python -m pytest chatbot/tests frontEnd/tests/test_chatbot_integration.py \
    frontEnd/tests/test_chatbot_widgets.py ngspiceSimulation/tests \
    frontEnd/tests/test_sim_doctor_integration.py
```

Result: 303 passed, which is the 280 tests of #649 plus 23
new ones. `git apply --check` is also clean on PR #654.

## What the patch changes

New files (no existing file is replaced):

* `src/chatbot/sim_doctor/`: the package, identical to `sim_doctor/` in this repository
* `src/frontEnd/tests/test_sim_doctor_integration.py`
* `src/ngspiceSimulation/tests/test_ngspice_console_log.py`

Additions to existing files (no existing line is modified):

* **`ngspiceSimulation/NgspiceWidget.py`** (+32 lines):
  `_write_console_log()` on a successful run, `_clear_console_log()`
  when a run starts. The `[eSim]` lines are filtered the same way as in
  `_write_error_log()`.
* **`frontEnd/Application.py`** (+19 lines): `_check_simulation_health()`
  in the success branch of `plotSimulationData`. It does nothing without
  the assistant, without a project, or with a chat widget that has no
  `review_simulation`.
* **`frontEnd/Chatbot.py`** (+166 lines): `SimDoctorWorker(QThread)`, the
  findings card `_doctor_bubble()`, and the methods `review_simulation`,
  `check_netlist_health`, `_run_doctor` and `_show_doctor_report`.
  * A report with problems starts its own chat session via `_new_chat()`,
    which saves the user's conversation first.
  * While a reply is streaming, the report waits and is shown when the
    reply ends, because the stream anchor would otherwise erase the card.
  * Only the newest check may report, so a late result of an older run is
    dropped.
  * Errors are caught before they reach Qt. Finished workers are deleted.
  * The text model is selected before asking.
  * The explanation goes through the existing `_launch_text_worker`, so
    streaming, Stop and Retry behave like any other reply.
  * The session badge is "Sim Health".
* **`frontEnd/ProjectExplorer.py`** (+16 lines): *Check Simulation
  Health* in the right-click menu, next to #649's *Analyze Netlist*.
