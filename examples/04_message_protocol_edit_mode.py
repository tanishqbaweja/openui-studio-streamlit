"""Incremental editing via `parse_message`, `parse_response_bundle`, and `merge_statements`."""

import streamlit as st
from openui_streamlit import (
    merge_statements,
    openui_library,
    parse_message,
    parse_response_bundle,
    render_openui,
)

st.title("OpenUI Message Protocol & Live Patch Mode")

BASE_PROGRAM = """
root = Stack([Header, Metrics])
Header = CardHeader("FY26 SaaS Spend Pulse", "Edit via incremental patches without regenerating the whole tree")
Metrics = Stack([
  Card([TextContent("Annual Run Rate", "small-heavy"), TextContent("$412,000", "large-heavy")]),
  Card([TextContent("Active Seats", "small-heavy"), TextContent("240", "large-heavy")])
], "row")
"""

PATCH_BUNDLE = """
]]>openui:content?id=patch-1
Metrics = Stack([
  Card([TextContent("Annual Run Rate", "small-heavy"), TextContent("$298,400 (-27.6%)", "large-heavy")]),
  Card([TextContent("Active Seats", "small-heavy"), TextContent("240 (capped 3%/yr)", "large-heavy")])
], "row")
]]>openui:context
{"note":"Applied after CFO 27.6% renewal counter-offer"}
]]>openui:end
"""

apply_patch = st.toggle("Apply incremental `]]>openui:` patch bundle", value=True)

active_program = BASE_PROGRAM
if apply_patch:
    bundle = parse_response_bundle(PATCH_BUNDLE, streaming=False)
    parsed = parse_message(PATCH_BUNDLE, streaming=False)
    active_program = merge_statements(BASE_PROGRAM, bundle["program"])
    st.caption(
        f"Parsed attributes: `{parsed['attributes']}` · context: `{parsed['context']}` · "
        f"isBundle={bundle['isBundle']} · end={parsed['end']}"
    )

render_openui(active_program, library=openui_library, key="patch_demo")
