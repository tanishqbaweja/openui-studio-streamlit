"""Zero-key example: closed-loop diagnostic self-healing (`auto_repair_program` + `merge_statements`)."""

import streamlit as st

from openui_streamlit import auto_repair_program, openui_library, render_openui

st.set_page_config(page_title="OpenUI Self-Healing Example", layout="wide")
st.title("Closed-Loop Diagnostic Self-Healing")

BROKEN_PROGRAM = "\n".join([
    "root = Stack([summary, mix])",
    'summary = Callout("info", "Q4 Margin", "Net margin: " + @Rund(42.73, 1) + "% (PyeChart demo)")',
    'mix = PyeChart(["Enterprise", "Growth", "Starter"], [148200, 51000, 18500], "donut")',
])

result = auto_repair_program(BROKEN_PROGRAM, library=openui_library)

if st.toggle("Apply auto_repair_program() patch", value=True):
    st.success(
        f"Healed {result['healedCount']} diagnostic(s) with a minimal patch — quoted strings stay intact."
    )
    st.code(result["patch"] or "", language="text")
    render_openui(result["repaired"], library=openui_library, key="repaired_ui", show_errors=True)
else:
    st.warning(f"Detected {len(result['initialErrors'])} diagnostic(s) before repair.")
    with st.expander("Generated LLM Repair Prompt (`build_repair_prompt`)", expanded=False):
        st.code(result["repairPrompt"], language="text")
    render_openui(BROKEN_PROGRAM, library=openui_library, key="broken_ui", show_errors=True)
