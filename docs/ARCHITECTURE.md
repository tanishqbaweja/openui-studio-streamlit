# OpenUI for Streamlit — Architecture

`openui-streamlit` implements a **pure-Python OpenUI Lang 1.0 runtime** paired with **82 native Streamlit + Plotly renderers**. There is no embedded React bundle, no iframe bridge, and no Node.js runtime requirement.

```mermaid
flowchart LR
    Src["LLM Stream or .oui Program"] --> Bundle["parse_message / parse_response_bundle"]
    Bundle --> Parser["StreamParser (line AST + Pratt exprs)"]
    Parser --> Runtime["RendererRuntime"]
    Runtime --> Store["StateStore ($state two-way bindings)"]
    Runtime --> Query["QueryManager (Query / Mutation tools)"]
    Runtime --> Eval["AST Evaluator + Builtins (@Filter/@Sort/@Round)"]
    Eval --> Tree["Evaluated Element Tree"]
    Tree --> Render["82 Native Streamlit & Plotly Renderers"]
    Runtime -.-> Hooks["on_action / on_error / on_chunk"]
    Parser -.-> Export["export_to_streamlit_py (.py compiler)"]
    Parser -.-> Trace["data_sources() lineage tracer"]
```

## Module Layout

| Module | Responsibility |
| --- | --- |
| `openui_streamlit/lang_core/parser.py` | Incremental streaming line parser, statement hoisting, and Pratt expression parser matching `@openuidev/lang-core@1.3.1` |
| `openui_streamlit/lang_core/evaluator.py` | Reactive `$state` resolution, safe expression evaluation, and AST validation |
| `openui_streamlit/lang_core/builtins.py` | Spec built-ins (`@Filter`, `@Sort`, `@Sum`, `@Avg`, `@Count`, `@Round`, `@Each`, `@Set`, `@Reset`, `@Run`, `@OpenUrl`, `@ToAssistant`) |
| `openui_streamlit/lang_core/store.py` | Reactive state store with deterministic snapshot keys for Streamlit reruns |
| `openui_streamlit/lang_core/query_manager.py` | Tool invocation engine with `Query()` caching, `Mutation()` invalidation, and structured `McpToolError` / `ToolNotFoundError` |
| `openui_streamlit/lang_core/runtime.py` | Host-agnostic `RendererRuntime` plus `]]>openui:` message bundle parser (`parse_message`, `parse_response_bundle`) |
| `openui_streamlit/lang_core/merge.py` | Edit-mode statement merging (`merge_statements`) with unreachable-branch GC |
| `openui_streamlit/lang_core/repair.py` | Spec-native closed-loop diagnostic self-healing (`build_repair_prompt`, `suggest_local_patch`, `auto_repair_program`) using token-safe fuzzy replacement + `merge_statements()` |
| `openui_streamlit/lang_core/prompt.py` | Generates the full OpenUI Lang 1.0 LLM system prompt (`34,661` chars across all 82 standard components) |
| `openui_streamlit/renderers/` | Native Streamlit & Plotly widgets (`layout.py`, `content.py`, `data_display.py`, `forms.py`, `charts.py`) with streaming-safe defensive guards and HTML escaping |
| `openui_streamlit/streamlit_renderer.py` | `render_openui()` and progressive `render_stream()` with `on_action`, `on_error`, and `on_chunk` hooks |
| `openui_streamlit/export.py` | Standalone `.py` compiler (`export_to_streamlit_py`, `write_exported_app`) with backslash/quote/`json.dumps` escaping |
| `openui_streamlit/llm.py` | Streaming adapters for OpenAI-compatible APIs (`timeout=30.0`, `max_retries=1`), Gemini, Nebius Token Factory, and Monid (`create_monid_tool`) |
| `openui_streamlit/cli.py` | 15 CLI commands: `info`, `components`, `coverage`, `doctor`, `init`, `prompt`, `check --strict`, `stream-check`, `repair`, `trace`, `merge`, `convert`, `bench`, `export --streaming`, `demo` |

## Streaming & Partial-Frame Safety

During token-by-token streaming, intermediate AST nodes can contain incomplete arrays, `None` properties, inverted slider bounds, invalid partial dates, or stringified numbers. Every renderer validates container types, guards `bool`-as-`int`, clamps heights and slider steps, escapes untrusted HTML inside custom KPI markup, restricts all 8 `st.image()` call sites via `is_safe_image_src()` (allowing only `http(s)` URLs and raster base64 data URIs while blocking `file://`, local paths, `javascript:`, and SVG data URIs), and guards `validate_field()` against malformed rule arguments so live UIs render smoothly and safely.

## Cross-Language Parity & Verification

- **Official Conformance:** `71 / 71` (`59` spec + `12` interaction fixtures) via `tests/test_conformance.py` and `tests/test_interactions.py`.
- **Differential TS Fuzzing:** `benchmarks/diff_vs_ts_reference.py` validates `1,159` programs / `297,044` streamed 1-character prefix states against `@openuidev/lang-core@1.3.1` with `0` structural or error-code mismatches.
- **Clean-Room Wheel:** `benchmarks/verify_wheel_isolated.py` installs `dist/*.whl` into a temporary directory outside the repo checkout and verifies imports and all 14 non-interactive CLI commands (`info`, `components`, `coverage`, `doctor`, `prompt`, `init`, `check --strict`, `stream-check`, `repair`, `trace`, `export --streaming`, `bench`, `merge`, `convert`).

## Extending the Library

```python
import streamlit as st
from openui_streamlit import define_component, define_function, openui_library, render_openui

Badge = define_component(
    name="Badge",
    description="Compact status badge",
    props_schema={"type": "object", "properties": {"label": {"type": "string"}}, "required": ["label"]},
    renderer=lambda node, _ctx: st.success(node["props"]["label"]),
)

Double = define_function(
    name="Double",
    description="Double a number",
    params_schema={"type": "object", "properties": {"n": {"type": "number"}}, "required": ["n"]},
    fn=lambda args: args["n"] * 2,
)

custom_lib = openui_library.extend(add=[Badge], functions=[Double])
render_openui('root = Stack([Badge("Score: " + @Double(50))])', library=custom_lib)
```
