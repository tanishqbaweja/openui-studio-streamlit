"""Measure real Python StreamParser incremental chunk latency & throughput."""

import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from demo.scenarios import (
    KITCHEN_SINK_82,
    SCENARIO_CONFIGURATOR,
    SCENARIO_EXEC_CLOSE,
    SCENARIO_REVENUE_OPS,
    SCENARIO_TOOL_WORKFLOW,
)
from openui_streamlit.lang_core import create_streaming_parser
from openui_streamlit.standard_library import openui_library


def bench_program(label: str, prog: str, chunk_size: int = 24, rounds: int = 8) -> None:
    schema = openui_library.to_json_schema()
    latencies_ms = []
    total_chars = 0
    total_sec = 0.0

    for _ in range(rounds):
        sp = create_streaming_parser(schema, openui_library.root)
        for i in range(0, len(prog), chunk_size):
            chunk = prog[i : i + chunk_size]
            t0 = time.perf_counter()
            sp.push(chunk, complete=(i + chunk_size >= len(prog)))
            dt = time.perf_counter() - t0
            latencies_ms.append(dt * 1000.0)
            total_sec += dt
            total_chars += len(chunk)

    sorted_lat = sorted(latencies_ms)
    p50 = statistics.median(sorted_lat)
    p95 = sorted_lat[min(len(sorted_lat) - 1, int(len(sorted_lat) * 0.95))]
    cps = total_chars / max(total_sec, 1e-6)
    print(f"{label:<22} {len(prog.encode('utf-8')):>6,} B | p50={p50:5.2f} ms | p95={p95:5.2f} ms | {cps:>9,.0f} chars/s")


def main() -> None:
    print(f"{'Scenario':<22} {'Size':>8} | {'p50':>11} | {'p95':>11} | {'Throughput':>16}")
    print("-" * 78)
    for label, prog in (
        ("Revenue & Ops Pulse", SCENARIO_REVENUE_OPS),
        ("Exec Financial Close", SCENARIO_EXEC_CLOSE),
        ("Pricing Configurator", SCENARIO_CONFIGURATOR),
        ("Incident Tool Queue", SCENARIO_TOOL_WORKFLOW),
        ("All 82 Components", KITCHEN_SINK_82),
    ):
        bench_program(label, prog)


if __name__ == "__main__":
    main()
