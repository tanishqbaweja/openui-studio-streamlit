"""Example 05: Executive Financial Close dashboard with stackGroups, semiCircular Pie, Bubble Scatter & on_error."""

import streamlit as st

from openui_streamlit import openui_library, render_openui, render_stream

EXEC_CLOSE_PROGRAM = """$case = "base"
root = Stack([hero, controls, kpis, boardGrid, varianceCard])
hero = Card([CardHeader("Executive Financial Close", "Grouped stackGroups bars, 180-deg semiCircular donut, bubble scatter & @Round scenario math")], "sunk")
controls = Card([FormControl("Forecast Case", RadioGroup("case", [RadioItem("Downside (0.85x)", "Conservative close", "down"), RadioItem("Base Plan (1.0x)", "Board operating plan", "base"), RadioItem("Upside (1.18x)", "Beat & raise case", "up")], "base", null, $case))], "card")
mult = $case == "up" ? 1.18 : ($case == "down" ? 0.85 : 1.0)
arrVal = @Round(1480 * mult, 0)
costVal = @Round(410 * ($case == "up" ? 1.05 : 1.0), 0)
marginPct = @Round(((arrVal - costVal) / arrVal) * 100, 1)
kpis = OverviewCardBlock([kArr, kCost, kMargin])
kArr = OverviewCardItem("arr", IconText(Icon("dollar-sign"), "inverted", "md", "Quarterly Bookings", "USD ($k) live case"), MetricIndicatorInline("$" + arrVal + "k", $case + " case", {direction: $case == "down" ? "down" : "up", value: $case == "up" ? 18 : ($case == "down" ? 15 : 9)}))
kCost = OverviewCardItem("cost", IconText(Icon("layers"), "warning", "md", "Operating Spend", "Infra + R&D + GTM"), MetricIndicatorInline("$" + costVal + "k", "vs $420k budget", {direction: "down", value: 2.4}))
kMargin = OverviewCardItem("margin", IconText(Icon("shield-check"), "success", "md", "Contribution Margin", "Live @Round formula"), MetricIndicatorInline("" + marginPct + "%", "target 70%+", {direction: marginPct >= 70 ? "up" : "down", value: marginPct}))
boardGrid = Card([CardHeader("Revenue vs Spend & Capital Allocation", "Native Plotly stackGroups + semiCircular PieChart + 3D Bubble Scatter"), Tabs([TabItem("stack", "Grouped Stacked Bar", [stackChart]), TabItem("semi", "180° Allocation Gauge", [semiPie, allocBar]), TabItem("bubble", "ARR Bubble Matrix", [bubbleChart])])])
stackChart = BarChart(["Q1", "Q2", "Q3", "Q4"], [Series("Core", [820, 910, 1020, @Round(1140 * mult, 0)]), Series("Expansion", [140, 190, 260, @Round(340 * mult, 0)]), Series("Infra", [110, 118, 126, 134]), Series("R&D", [240, 252, 264, 276])], "grouped", "Quarter", "USD ($k)", 320, {Core: "Revenue", Expansion: "Revenue", Infra: "Cost", "R&D": "Cost"})
semiPie = PieChart(["R&D", "GTM", "Cloud Infra", "G&A"], [276, 195, 134, 88], "donut", "semiCircular")
allocBar = SingleStackedBarChart(["Approved", "Pending CFO", "Reserved"], [72, 18, 10])
bubbleChart = ScatterChart([ScatterSeries("Enterprise Cohorts", [Point(22, 84, 180), Point(38, 92, 420), Point(54, 96, 680)]), ScatterSeries("Growth Cohorts", [Point(18, 72, 110), Point(31, 79, 240)])], "Payback Efficiency", "Net Retention %")
varianceCard = Card([CardHeader("Close Sign-Off Ledger", "Editable variance tracker"), EditableTable("cfo_close", [{type: "text", key: "line", header: "Line Item"}, {type: "number", key: "delta", header: "Delta ($k)"}, {type: "select", key: "state", header: "Approval", options: [{value: "approved", label: "Approved"}, {value: "review", label: "In Review"}]}], [{id: "l1", values: ["Enterprise Renewals", 142, "approved"]}, {id: "l2", values: ["GPU Inference Spend", -28, "review"]}, {id: "l3", values: ["APAC Expansion", 64, "approved"]}])])
"""

st.set_page_config(page_title="OpenUI · Executive Financial Close", page_icon="📊", layout="wide")
st.title("Executive Financial Close (OpenUI Lang 1.0)")

diagnostics = []


def _capture_errors(errs):
    diagnostics.extend(errs)


if st.button("▶ Replay Live Stream", type="primary"):
    render_stream(
        (EXEC_CLOSE_PROGRAM[i : i + 36] for i in range(0, len(EXEC_CLOSE_PROGRAM), 36)),
        library=openui_library,
        on_error=_capture_errors,
        key="exec_close_example",
    )
else:
    render_openui(
        EXEC_CLOSE_PROGRAM,
        library=openui_library,
        on_error=_capture_errors,
        key="exec_close_example",
    )

if diagnostics:
    st.warning(f"Diagnostics captured via on_error: {diagnostics}")
