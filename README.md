# OpenUI Studio for Streamlit

A pure-Python **OpenUI Lang 1.0** runtime and **82-component native Streamlit renderer** for Generative UI. Official OpenUI ships runtimes for React, Vue, Svelte, Angular, Swift, Kotlin, and `py-server` — **`openui-streamlit` fills the missing native Python/Streamlit renderer gap** with no React runtime and no iframes: OpenUI programs parse, stream progressively, evaluate expressions, manage reactive `$state`, run `Query()` / `Mutation()` tools, and draw directly with native Streamlit widgets and Plotly charts.

## Run the studio from a clean environment

```bash
python -m pip install "git+https://github.com/tanishqbaweja/openui-studio-streamlit.git"
openui-streamlit demo
```

Use **Type while streaming** to see native controls survive a stream. Choose **Play stream**, type a name and press Enter while the remaining statements arrive. Change the guest count and watch the cost chart update. Pause, step and rewind without losing the name. No key is needed.

The wheel includes the whole showcase. The [replay example](openui_streamlit/showcase/dinner.py) uses `render_replay` to keep the same widget keys across timed Streamlit fragments. Each new chunk extends the program, preserving input state. Use `render_stream` for a blocking iterator and `render_replay` for interactive finite playback.

## Inspect and export a dashboard

From a Python virtual environment in the repository, run `python -m pip install -e .` and `python -m streamlit run demo/app.py`. No model key is required. Edit the source and click **Stream OpenUI Program Live**. Open **Inspect streaming timeline** to see when the root appeared and which references resolved. The JSON download contains timings and counts, without the program or widget values.

For fast token streams, request a preview draw limit. Every chunk still reaches the runtime. The first root and final render always draw.

```python
from openui_streamlit import render_stream

frames = []
source = 'root = Card([TextContent("Hello from Python")])'
render_stream(iter(source), max_fps=24, delay_sec=0.02, on_frame=frames.append)
```

The optional `on_frame` callback receives a frozen `StreamFrame` after each update including finalization. Durations measure server work. Leaving `max_fps` unset preserves per-chunk drawing.

![Stream diagnostics](docs/stream-diagnostics.png)

| Stack | Official OpenUI Package | Native UI Renderer |
| --- | --- | --- |
| React / Vue / Svelte / Angular | `react-lang` + `react-ui`, `vue-lang`, `svelte-lang`, `angular-lang` | Official |
| iOS / Android | `swift-lang`, `kotlin-lang` | Official |
| Python Backend | `py-server` | Server-only (no UI) |
| **Python / Streamlit UI** | **Missing upstream** | **`openui-streamlit` (`82/82` · `71/71` · `297,044/297,044` parity · `0` iframes)** |

## Highlights

- **Cross-Language Verified OpenUI 1.0 Conformance:** Passes all **59 / 59** official `spec/fixtures/1.0` fixtures + **12 / 12** interaction tests (**71 / 71**), **169 / 169** total `pytest` tests (including closed-loop diagnostic self-healing via `auto_repair_program` / `suggest_local_patch` / `build_repair_prompt` & `openui-streamlit repair`, `Query()` + `Mutation()` stub export, evaluator `Ternary`/`Arr`/`Obj`/`&&`/`||` library forwarding & ASCII-digit guard, all 6 `examples/*.py`, standalone exported `.py` apps with streaming replay, `on_error` hook + Section 10 throwing-renderer & async action crash isolation, stable `Library` runtime reuse across inline `extend()` + stale render-error clearing, `QueryManager` stale-error clearing & rapid-swap cache cleanup, renderer `imageSize`/trend-`%%`/`EditableTable` guards, `CLI` bundle error & `tool` template checks, LLM `timeout`/`max_retries` guards, `python -m openui_streamlit --version`, `openui-streamlit init`, `openui-streamlit stream-check`, `openui-streamlit bench`, `openui-streamlit components`, `openui-streamlit coverage`, `openui-streamlit doctor`, `openui-streamlit merge`, `openui-streamlit convert`, `SCENARIO_EXEC_CLOSE` `stackGroups`/`semiCircular`/bubble scenario, `merge_statements` + LLM/Monid wrappers incl. HTTP `404`/`429`/`402`, server-side `st.secrets`/env isolation in `demo/app.py`, partial-streaming renderer edge cases, image URI allowlist & malformed rule guards, deep `@Each` inline prop evaluation, `EditableTable` duplicate-header dedup, `TextArea` row clamping & `DatePicker` range normalization, chart `bool` prop guards, ECMA-262 numeric coercion parity, CLI parent-dir creation, export escaping, and Plotly chart spec fidelity tests!), **AND 297,044 / 297,044 streamed 1-character prefix states** across 1,159 programs (54 conformance fixtures + 5 demo scenarios including `SCENARIO_EXEC_CLOSE` and `KITCHEN_SINK_82` + 1,100 grammar-fuzzed programs including `Query()`, `Mutation()`, `@Filter`/`@Sum`/`@Round`, and nested ternaries) checked differentially with deep AST equality against the real `@openuidev/lang-core@1.3.1` TypeScript reference with **0 structural, AST, or error-code mismatches** (`benchmarks/diff_vs_ts_reference.py`).
- **True 82 / 82 Standard Components (Zero Diagnostics):** Every single component in `openuiLibrary` rendered natively via `st.*` containers, non-truncating HTML-escaped KPI cards (`$148,200`, `2,840`, `3` with trend pills & strikethrough), forms, and theme-transparent Plotly charts (including `BarChart(stackGroups=...)`, true 180° `PieChart(appearance="semiCircular")`, normalized bubble `ScatterChart`, `_safe_height`, and dark/light polar gridlines) — verified zero `OpenUI Diagnostics` warnings and zero `stException` errors in live browser and `AppTest`.
- **Full Protocol, Self-Healing, Standalone Export, Lineage & Provider Support:** Includes `.streamlit/secrets.toml.example` for Streamlit Community Cloud deploy, interactive **⏱ Time-Travel Stream Scrubber** in Tab 1 (inspect any exact partial prefix live), live **Streaming Telemetry (`TTFW`, `p50/p95 ms`, `ch/s`)**, **Edit Mode unified statement diff** + **Closed-Loop Diagnostic Self-Healing (`auto_repair_program` / `suggest_local_patch` / `build_repair_prompt` / `openui-streamlit repair`)** in Tab 3, **`on_error`** callback hooks on `render_openui`/`render_stream`, **4 zero-key showcase scenarios** (incl. **Executive Financial Close** with `stackGroups`, 180° `semiCircular` PieChart & bubble `ScatterChart`) with a live **OpenUI vs JSON AST Wire Size** race bar in Tab 1, **`Reset Chat`** in Tab 5 Copilot, one-click **`⬇ Export Standalone Streamlit .py`** (`openui_streamlit.export` + `openui-streamlit export --streaming`), `openui-streamlit trace`, `openui-streamlit bench`, `data_sources()` Query/`$state` provenance tracer, `]]>openui:` message bundle parser (`parse_message`, `parse_response_bundle`), `merge_statements`, hardened Monid `create_monid_tool()` + live **Monid Answer Desk**, and `stream_openai_compatible`, `stream_gemini`, and `stream_nebius` (defaulting to `deepseek-ai/DeepSeek-V4.1-Flash-1017`).
- **Working Examples ([`examples/`](examples/README.md)):** [`01_quickstart.py`](examples/01_quickstart.py), [`02_streaming_chat.py`](examples/02_streaming_chat.py), [`03_custom_monid_tool.py`](examples/03_custom_monid_tool.py), [`04_message_protocol_edit_mode.py`](examples/04_message_protocol_edit_mode.py), [`05_exec_close_dashboard.py`](examples/05_exec_close_dashboard.py), and [`06_self_healing_repair.py`](examples/06_self_healing_repair.py) — plus [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) pipeline guide.

![OpenUI Streamlit KPI Overview and Growth Mix](docs/screenshot-kpi-growth.png)
![OpenUI Streamlit 82 Components Showcase](docs/screenshot-kitchen-sink.png)
![OpenUI Streamlit Multi-Turn Copilot](docs/screenshot-copilot.png)
![OpenUI Streamlit Tab 4 Monid Desk and In-App Verification](docs/screenshot-tab4-verify.png)

## Quick Start

```bash
pip install -e ".[dev]"
streamlit run demo/app.py
```

Use in your own Streamlit app:

```python
from openui_streamlit import render_openui, openui_library

program = '''
root = Card([CardHeader("Sales"), BarChart(["Jan", "Feb", "Mar"], [Series("USD", [120, 180, 240])])])
'''
render_openui(program, library=openui_library)
```

## CLI, Differential Fuzzer & Token Benchmark

```bash
openui-streamlit --version
python -m openui_streamlit --version
openui-streamlit info
openui-streamlit components
openui-streamlit coverage
openui-streamlit doctor
openui-streamlit init my_starter.py --template revenue --streaming
openui-streamlit prompt
openui-streamlit check --strict examples/revenue_ops.oui
openui-streamlit stream-check examples/revenue_ops.oui --chunk-size 16
openui-streamlit repair broken.oui -o healed.oui --json
openui-streamlit trace examples/revenue_ops.oui
openui-streamlit merge base.oui patch.oui -o merged.oui
openui-streamlit convert tree.json -o out.oui --stats
openui-streamlit bench --iterations 10
openui-streamlit export examples/revenue_ops.oui -o my_app.py --title "Revenue Ops" --streaming
openui-streamlit demo
python benchmarks/token_benchmark.py
python benchmarks/perf_benchmark.py
python benchmarks/diff_vs_ts_reference.py
python benchmarks/verify_wheel_isolated.py
```

Measured OpenUI Lang 1.0 vs evaluated JSON AST byte savings (`benchmarks/token_benchmark.py`) and pure-Python parse/eval latency (`benchmarks/perf_benchmark.py`):

| Scenario | OpenUI (B) | JSON AST (B) | Savings | p50 / p95 Parse+Eval | Stream Throughput |
| --- | ---: | ---: | ---: | ---: | ---: |
| Revenue & Ops Pulse | 2,855 | 8,886 | **67.9%** | `0.83 / 1.55 ms` | `28,370 chars/s` |
| Exec Financial Close | 3,188 | 8,935 | **64.3%** | `0.85 / 1.83 ms` | `26,897 chars/s` |
| Pricing Configurator | 2,460 | 7,297 | **66.3%** | `0.72 / 1.26 ms` | `32,636 chars/s` |
| Incident Tool Queue | 1,757 | 5,855 | **70.0%** | `0.61 / 0.99 ms` | `41,197 chars/s` |
| All 82 Components | 6,720 | 24,237 | **72.3%** | `1.46 / 4.03 ms` | `14,012 chars/s` |

## Verification

```bash
pytest -v
```
