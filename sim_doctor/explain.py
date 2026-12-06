"""Turn a report into words: a grounded prompt for the local LLM, plus an
offline explanation that needs no model at all.

The checks are deterministic; the model only explains them. The prompt
gives it the measured facts and tells it not to invent others, which keeps
a 3B model (eSim's default qwen2.5:3b) on track.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Optional

from .findings import ERROR, WARNING
from .report import Report

OLLAMA_URL = "http://localhost:11434"
DEFAULT_MODEL = "qwen2.5:3b"
MAX_NETLIST_LINES = 60

SYSTEM_PROMPT = (
    "You are the Simulation Doctor inside eSim, an open-source circuit design"
    " tool that uses KiCad and ngspice. A student just simulated a circuit."
    " Automatic checks found the problems listed below; they are measured"
    " facts. Explain them in simple words: for each one say what it means for"
    " the circuit and exactly what to change in eSim. Use only the facts"
    " given. Do not invent component names, values or results. If one problem"
    " is the cause of others (for example a wrong resistor value causing a"
    " huge supply current), say so first. Be brief: one short paragraph per"
    " problem, most serious first."
)


def build_prompt(report: Report) -> str:
    """Turn a report into the prompt the language model answers."""
    lines = ["Problems found by the Simulation Doctor:"]
    for i, f in enumerate(report.findings, 1):
        lines.append(f"{i}. [{f.severity.upper()} {f.code}] {f.title}")
        lines.append(f"   Facts: {f.detail}")
        lines.append(f"   Known fix: {f.suggestion}")
    if report.netlist is not None:
        body = [
            line
            for line in report.netlist.lines
            if line.strip() and not line.startswith("*")
        ]
        lines.append("")
        lines.append("Netlist (first lines):")
        lines.extend(body[:MAX_NETLIST_LINES])
    return "\n".join(lines)


def offline_explanation(report: Report) -> str:
    """A complete explanation built from the findings alone (no LLM)."""
    if not report.findings:
        extra = (" " + " ".join(report.notes)) if report.notes else ""
        return "The Simulation Doctor found no problems." + extra
    out = [f"Simulation Doctor: {report.summary()}.", ""]
    for f in report.findings:
        tag = {ERROR: "Error", WARNING: "Warning"}.get(f.severity, "Note")
        out.append(f"{tag} ({f.code}): {f.title}")
        out.append(f"  {f.detail}")
        out.append(f"  What to do: {f.suggestion}")
        out.append("")
    for note in report.notes:
        out.append(f"Note: {note}")
    return "\n".join(out).rstrip()


def ask_ollama(
    report: Report,
    model: str = DEFAULT_MODEL,
    url: str = OLLAMA_URL,
    timeout: float = 120.0,
) -> Optional[str]:
    """Ask the local model to explain the report. Returns None when Ollama is
    not running or fails, so callers fall back to offline_explanation()."""
    if not report.findings:
        return None
    payload = json.dumps({
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_prompt(report)},
        ],
        "options": {"temperature": 0.2},
    }).encode("utf-8")
    request = urllib.request.Request(
        f"{url}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError):
        return None
    text = (body.get("message") or {}).get("content", "").strip()
    return text or None


def explain(
    report: Report, use_llm: bool = True, model: str = DEFAULT_MODEL
) -> str:
    """Explain a report, by the local model if possible, else
    without it.
    """
    if use_llm:
        answer = ask_ollama(report, model=model)
        if answer:
            return answer
    return offline_explanation(report)
