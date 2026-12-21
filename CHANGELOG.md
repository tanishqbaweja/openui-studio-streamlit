# Changelog

## 1.0.0 — Burn The Chat Buildathon Release

### Streaming

- Added interactive fragment replay, a dinner planner example and a wheel-installable showcase.

- Added optional preview throttling, per-update measurements and an exportable timeline for the editable demo.

### OpenUI Lang 1.0 Runtime & Conformance
- Pure-Python parser, streaming evaluator, reactive `$state` store, `Query()` / `Mutation()` engine, `define_function`, `define_action`, `library.extend()`, and `]]>openui:` message bundle protocol (`parse_message`, `parse_response_bundle`).
- **71 / 71** official OpenUI conformance fixtures passing (`59 / 59` spec + `12 / 12` interaction).
- **297,044 / 297,044** streamed 1-char prefix states cross-language verified against `@openuidev/lang-core@1.3.1` with **0 structural, deep-AST, or error-code mismatches**.
- **169 / 169** total `pytest` tests passing (including closed-loop diagnostic self-healing via `auto_repair_program` / `suggest_local_patch` / `build_repair_prompt` with `no-root` synthesis & `openui-streamlit repair`, all 6 `examples/*.py`, standalone exported apps with `Query()` + `Mutation()` tool stubs, `on_error` recovery hook, `cli init`, `cli stream-check`, `cli bench`, `cli components`, `cli coverage`, `cli doctor`, `cli merge`, `cli convert`, `SCENARIO_EXEC_CLOSE`, evaluator `Ternary`/`Arr`/`Obj`/logical `library` forwarding & ASCII-digit guard, partial-streaming renderer edge cases & `None` option filtering across `Select`/`RadioGroup`/`Chips`/`OptionCards`, image URI allowlist & malformed rule guards, deep `@Each` inline prop evaluation, `EditableTable` duplicate-header dedup, CLI parent-dir creation, export escaping, and Plotly chart spec fidelity incl. `RadarChart` bool/`NaN` sanitization).

### 82 / 82 Native Streamlit & Plotly Renderer
- Renders all 82 standard OpenUI components natively with zero diagnostics warnings and zero React iframes.
- Non-truncating HTML-escaped KPI cards (`MetricIndicatorInline` / `MetricIndicatorWithStrikethrough`) with pill trend badges and strikethrough comparison.
- Full Plotly chart fidelity: `BarChart(stackGroups=...)`, true 180° `PieChart(appearance="semiCircular")`, normalized bubble `ScatterChart`, `AreaChart` `tozeroy` / `stackgroup="one"`, `_safe_height`, and dark/light polar gridlines.

### Developer Tooling, Export & Performance
- CLI (15 commands): `openui-streamlit info`, `components`, `coverage`, `doctor`, `init`, `prompt`, `check --strict`, `stream-check`, `repair`, `trace`, `merge`, `convert`, `bench`, `export --streaming`, and `demo`.
- Added Tab 3 **Closed-Loop Diagnostic Self-Healing (`auto_repair_program`)** demo, `examples/06_self_healing_repair.py`, Tab 1 **⏱ Time-Travel Stream Scrubber** + live **Streaming Telemetry (`TTFW`, `Frames`, `p50/p95 ms`, `ch/s`)**, Tab 3 **Unified Statement Diff** (`difflib`), `@RatioPct` `define_function` demo in Tab 4, `docs/ARCHITECTURE.md` (Mermaid pipeline guide), `examples/05_exec_close_dashboard.py`, optional `on_error` callback parameter to `render_openui()` / `render_stream()`, standalone `openui-streamlit bench` & `components` CLI subcommands, 4th showcase scenario `SCENARIO_EXEC_CLOSE` (`BarChart(stackGroups=...)`, 180° `semiCircular` PieChart, bubble `ScatterChart`, `EditableTable`), and live Tab 1 OpenUI vs JSON AST Wire Size bar.
- Security & robustness hardening: added `is_safe_image_src()` allowlist across all 8 `st.image()` call sites (blocking `file://`, local server paths, `javascript:`, and `data:image/svg+xml`), guarded `validate_field()` against non-numeric/`bool`/`NaN` rule arguments, and validated nested `props` dicts during partial streaming.
- Hardened `forms.py`, `data_display.py`, `content.py`, `layout.py`, `charts.py`, and `llm.py` against partial-streaming non-list props, `bool`-as-`int`, `min==max`/`min>max` sliders, invalid dates, all-zero semi-pie charts, dropped `height`, double-minus trend badges, and non-dict `providerResponse` payloads.
- Standalone compiler: `export_to_streamlit_py()` / `write_exported_app()` safely escapes backslashes, triple quotes, titles, and tool names (`json.dumps`), emitting self-contained runnable Streamlit `.py` apps with `TOOLS` stubs and optional `Replay Stream` mode.
- Interactive demo includes one-click **`⬇ Export Standalone Streamlit .py`** and **`⬇ Download System Prompt (34,661 chars)`**.
- Verified clean-room wheel (`dist/openui_streamlit-1.0.0-py3-none-any.whl`) and `.streamlit/secrets.toml.example` for Streamlit Community Cloud deploy.
- Measured OpenUI vs JSON AST savings: **64.3% – 72.3%** (`All 82 Components`: `6,720 B` vs `24,237 B`, `p50 1.46 ms`, `Exec Financial Close`: `3,188 B` vs `8,935 B`, `p50 0.85 ms`, `Incident Tool Queue`: `1,757 B` vs `5,855 B`, `p50 0.61 ms`, up to `41,197 chars/s`).
