"""Minimal 15-line OpenUI Lang 1.0 + Streamlit quickstart."""

import streamlit as st
from openui_streamlit import openui_library, render_openui

st.set_page_config(page_title="OpenUI Quickstart", layout="wide")
st.title("OpenUI for Streamlit — Quickstart")

program = """
$threshold = [75]
root = Stack([hdr, sliderCtrl, chart])
hdr = Card([CardHeader("Latency vs SLA Threshold", "Interactive $state slider with zero LLM calls")])
sliderCtrl = FormControl("SLA Target (ms)", Slider("threshold", "discrete", 20, 200, 5, [75], "ms", null, $threshold))
chart = BarChart(["Mon", "Tue", "Wed", "Thu", "Fri"], [Series("p95 Latency (ms)", [62, 74, 88, 69, 58]), Series("Target (ms)", [$threshold[0], $threshold[0], $threshold[0], $threshold[0], $threshold[0]])], "grouped")
"""

render_openui(program, library=openui_library)
