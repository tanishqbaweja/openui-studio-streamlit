# Examples — OpenUI for Streamlit

All six Python apps run in **zero-key mode** right after `pip install -e ".[dev]"` and are smoke-tested automatically by `tests/test_examples_and_exports.py`.

| File | Demonstrates | Run Command |
| --- | --- | --- |
| [`01_quickstart.py`](01_quickstart.py) | Minimal 17-line `render_openui()` native dashboard | `streamlit run examples/01_quickstart.py` |
| [`02_streaming_chat.py`](02_streaming_chat.py) | Progressive `render_stream()` chat UI + live `Query()` + `@Filter` | `streamlit run examples/02_streaming_chat.py` |
| [`03_custom_monid_tool.py`](03_custom_monid_tool.py) | `define_component()`, `openui_library.extend()`, and `create_monid_tool()` (`queryParams`) | `streamlit run examples/03_custom_monid_tool.py` |
| [`04_message_protocol_edit_mode.py`](04_message_protocol_edit_mode.py) | `]]>openui:` message bundles + `merge_statements()` Edit Mode | `streamlit run examples/04_message_protocol_edit_mode.py` |
| [`05_exec_close_dashboard.py`](05_exec_close_dashboard.py) | `BarChart(stackGroups)`, 180° `semiCircular` PieChart, bubble `ScatterChart`, `on_error` hook | `streamlit run examples/05_exec_close_dashboard.py` |
| [`06_self_healing_repair.py`](06_self_healing_repair.py) | Closed-loop `auto_repair_program()` + `build_repair_prompt()` healing typos while keeping strings intact | `streamlit run examples/06_self_healing_repair.py` |

## Standalone `.oui` Programs

| File | CLI Command |
| --- | --- |
| [`revenue_ops.oui`](revenue_ops.oui) | `openui-streamlit check --strict examples/revenue_ops.oui` · `openui-streamlit stream-check examples/revenue_ops.oui --chunk-size 16` · `openui-streamlit trace examples/revenue_ops.oui` |
| [`exec_close.oui`](exec_close.oui) | `openui-streamlit check --strict examples/exec_close.oui` · `openui-streamlit stream-check examples/exec_close.oui --chunk-size 16` · `openui-streamlit export examples/exec_close.oui -o app.py --streaming` |

## Editable replay

Run `streamlit run examples/edit_during_stream.py`. Press Play stream and edit the first field before the rest arrives.
