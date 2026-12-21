"""Benchmark OpenUI Lang 1.0 byte & token compactness vs equivalent evaluated JSON AST."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from demo.scenarios import (
    KITCHEN_SINK_82,
    SCENARIO_CONFIGURATOR,
    SCENARIO_EXEC_CLOSE,
    SCENARIO_REVENUE_OPS,
    SCENARIO_TOOL_WORKFLOW,
)
from openui_streamlit.lang_core import RendererRuntime
from openui_streamlit.standard_library import openui_library


def main() -> None:
    scenarios = [
        ("Revenue & Ops Pulse", SCENARIO_REVENUE_OPS),
        ("Exec Financial Close", SCENARIO_EXEC_CLOSE),
        ("Pricing Configurator", SCENARIO_CONFIGURATOR),
        ("Incident Tool Queue", SCENARIO_TOOL_WORKFLOW),
        ("All 82 Components", KITCHEN_SINK_82),
    ]
    print(f"{'Scenario':<24} {'OpenUI (B)':>11} {'JSON AST (B)':>13} {'Savings':>9}")
    print("-" * 61)
    for label, prog in scenarios:
        rt = RendererRuntime(library=openui_library)
        tree = rt.update(prog, is_streaming=False)
        oui_bytes = len(prog.encode("utf-8"))
        json_bytes = len(json.dumps(tree["root"], separators=(",", ":")).encode("utf-8"))
        savings = (1 - oui_bytes / max(json_bytes, 1)) * 100
        print(f"{label:<24} {oui_bytes:>11,} {json_bytes:>13,} {savings:>8.1f}%")


if __name__ == "__main__":
    main()
