"""Plotly-powered native Streamlit chart renderers for all 13 OpenUI chart components."""

import math
from typing import Any, Dict, List

import plotly.graph_objects as go
import streamlit as st

from .context import RenderContext


def _extract_series(raw_series: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if not isinstance(raw_series, list):
        return out
    for s in raw_series:
        if isinstance(s, dict) and isinstance(s.get("props"), dict):
            sp = s["props"]
            vals = sp.get("values") if isinstance(sp.get("values"), list) else []
            out.append({"category": str(sp.get("category") or "Series"), "values": vals})
        elif isinstance(s, dict):
            vals = s.get("values") if isinstance(s.get("values"), list) else []
            out.append({"category": str(s.get("category") or "Series"), "values": vals})
    return out


def _as_list(val: Any) -> List[Any]:
    return val if isinstance(val, list) else []


def _is_num(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def _line_shape(variant: str) -> str:
    if variant == "natural":
        return "spline"
    if variant == "step":
        return "hv"
    return "linear"


def _safe_height(val: Any, default: int = 320) -> int:
    if isinstance(val, bool):
        return default
    try:
        parsed_f = float(val)
        if not math.isfinite(parsed_f):
            return default
        return max(120, min(900, int(parsed_f)))
    except (TypeError, ValueError, OverflowError):
        return default


def _normalize_bubble_sizes(zs: List[Any], min_px: float = 8.0, max_px: float = 34.0) -> List[float]:
    nums: List[float] = []
    for v in zs:
        if isinstance(v, bool):
            nums.append(0.0)
            continue
        try:
            f = float(v)
            nums.append(f if math.isfinite(f) else 0.0)
        except (TypeError, ValueError):
            nums.append(0.0)
    if not nums:
        return []
    lo, hi = min(nums), max(nums)
    if hi <= lo:
        return [14.0 for _ in nums]
    return [min_px + ((n - lo) / (hi - lo)) * (max_px - min_px) for n in nums]


def _apply_layout(fig: go.Figure, x_label: Any = None, y_label: Any = None, height: Any = None) -> go.Figure:
    fig.update_layout(
        margin=dict(l=20, r=20, t=28, b=24),
        height=_safe_height(height, 320),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        xaxis=dict(title=str(x_label) if x_label else None, showgrid=True, gridcolor="rgba(128,128,128,0.16)"),
        yaxis=dict(title=str(y_label) if y_label else None, showgrid=True, gridcolor="rgba(128,128,128,0.16)"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return fig


def render_bar_chart(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    labels = _as_list(p.get("labels"))
    series = _extract_series(p.get("series"))
    if not labels and not series:
        st.caption("Waiting for bar chart data...")
        return
    stack_groups = p.get("stackGroups") if isinstance(p.get("stackGroups"), dict) else {}
    fig = go.Figure()
    if stack_groups:
        # Grouped stacked bars: compute running base per stack group via offsetgroup + base
        running_base: Dict[str, List[float]] = {}
        for s in series:
            grp = str(stack_groups.get(s["category"], s["category"]))
            vals = [float(v) if _is_num(v) else 0.0 for v in s["values"]]
            bases = running_base.get(grp, [0.0] * len(vals))
            if len(bases) < len(vals):
                bases = bases + [0.0] * (len(vals) - len(bases))
            fig.add_trace(
                go.Bar(
                    name=s["category"],
                    x=labels,
                    y=vals,
                    base=bases[: len(vals)],
                    offsetgroup=grp,
                    legendgroup=grp,
                )
            )
            running_base[grp] = [bases[i] + vals[i] for i in range(len(vals))]
        barmode = "group"
    else:
        for s in series:
            fig.add_trace(go.Bar(name=s["category"], x=labels, y=s["values"]))
        barmode = "stack" if p.get("variant") == "stacked" else "group"
    fig.update_layout(barmode=barmode)
    _apply_layout(fig, p.get("xLabel"), p.get("yLabel"), p.get("height"))
    st.plotly_chart(fig, width="stretch", key=ctx.next_key(node, "bar"))


def render_horizontal_bar_chart(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    labels = _as_list(p.get("labels"))
    series = _extract_series(p.get("series"))
    if not labels and not series:
        st.caption("Waiting for horizontal bar chart data...")
        return
    fig = go.Figure()
    for s in series:
        fig.add_trace(go.Bar(name=s["category"], y=labels, x=s["values"], orientation="h"))
    fig.update_layout(barmode="stack" if p.get("variant") == "stacked" else "group")
    _apply_layout(fig, p.get("xLabel"), p.get("yLabel"), p.get("height"))
    st.plotly_chart(fig, width="stretch", key=ctx.next_key(node, "hbar"))


def render_line_chart(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    labels = _as_list(p.get("labels"))
    series = _extract_series(p.get("series"))
    if not labels and not series:
        st.caption("Waiting for line chart data...")
        return
    shape = _line_shape(str(p.get("variant") or "linear"))
    fig = go.Figure()
    for s in series:
        fig.add_trace(go.Scatter(name=s["category"], x=labels, y=s["values"], mode="lines+markers", line=dict(shape=shape)))
    _apply_layout(fig, p.get("xLabel"), p.get("yLabel"), p.get("height"))
    st.plotly_chart(fig, width="stretch", key=ctx.next_key(node, "line"))


def render_area_chart(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    labels = _as_list(p.get("labels"))
    series = _extract_series(p.get("series"))
    if not labels and not series:
        st.caption("Waiting for area chart data...")
        return
    shape = _line_shape(str(p.get("variant") or "linear"))
    is_stacked = p.get("variant") == "stacked"
    fig = go.Figure()
    for s in series:
        kwargs: Dict[str, Any] = dict(name=s["category"], x=labels, y=s["values"], mode="lines", line=dict(shape=shape))
        if is_stacked:
            kwargs["stackgroup"] = "one"
        else:
            kwargs["fill"] = "tozeroy"
        fig.add_trace(go.Scatter(**kwargs))
    _apply_layout(fig, p.get("xLabel"), p.get("yLabel"), p.get("height"))
    st.plotly_chart(fig, width="stretch", key=ctx.next_key(node, "area"))


def render_radar_chart(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    labels = _as_list(p.get("labels"))
    series = _extract_series(p.get("series"))
    if not labels and not series:
        st.caption("Waiting for radar chart data...")
        return
    fig = go.Figure()
    for s in series:
        vals = [float(v) if _is_num(v) else 0.0 for v in s["values"]]
        theta = list(labels)
        pair_len = min(len(vals), len(theta))
        vals = vals[:pair_len]
        theta = theta[:pair_len]
        if pair_len > 0:
            vals.append(vals[0])
            theta.append(theta[0])
        fig.add_trace(go.Scatterpolar(r=vals, theta=theta, fill="toself", name=s["category"]))
    fig.update_layout(
        margin=dict(l=20, r=20, t=24, b=24),
        height=_safe_height(p.get("height"), 340),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        polar=dict(
            bgcolor="rgba(0,0,0,0)",
            radialaxis=dict(gridcolor="rgba(128,128,128,0.22)", linecolor="rgba(128,128,128,0.22)"),
            angularaxis=dict(gridcolor="rgba(128,128,128,0.22)", linecolor="rgba(128,128,128,0.22)"),
        ),
    )
    st.plotly_chart(fig, width="stretch", key=ctx.next_key(node, "radar"))


def render_pie_chart(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    labels = _as_list(p.get("labels"))
    values = _as_list(p.get("values"))
    if not labels or not values:
        st.caption("Waiting for pie chart data...")
        return
    pair_len = min(len(labels), len(values))
    labels = list(labels[:pair_len])
    values = [max(0.0, float(v)) if _is_num(v) else 0.0 for v in values[:pair_len]]
    hole = 0.45 if p.get("variant") == "donut" else 0.0
    total = sum(values)
    is_semi = p.get("appearance") == "semiCircular" and total > 0
    if is_semi:
        fig = go.Figure(
            data=[
                go.Pie(
                    labels=labels + [""],
                    values=values + [total],
                    hole=hole if hole > 0 else 0.35,
                    rotation=270,
                    direction="clockwise",
                    sort=False,
                    textinfo="label+percent",
                    texttemplate=["%{label}: %{value}" for _ in labels] + [""],
                    hovertemplate=["%{label}: %{value}<extra></extra>" for _ in labels] + [""],
                    marker=dict(colors=[None] * len(labels) + ["rgba(0,0,0,0)"]),
                    showlegend=False,
                )
            ]
        )
    else:
        fig = go.Figure(data=[go.Pie(labels=labels, values=values, hole=hole)])
    fig.update_layout(
        margin=dict(l=10, r=10, t=24, b=10),
        height=_safe_height(p.get("height"), 320),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    st.plotly_chart(fig, width="stretch", key=ctx.next_key(node, "pie"))


def render_radial_chart(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    labels = _as_list(p.get("labels"))
    values = _as_list(p.get("values"))
    if not labels or not values:
        st.caption("Waiting for radial chart data...")
        return
    pair_len = min(len(labels), len(values))
    if pair_len == 0:
        st.caption("Waiting for radial chart data...")
        return
    clean_vals = [float(v) if _is_num(v) else 0.0 for v in values[:pair_len]]
    fig = go.Figure(go.Barpolar(r=clean_vals, theta=labels[:pair_len]))
    fig.update_layout(
        margin=dict(l=20, r=20, t=24, b=24),
        height=_safe_height(p.get("height"), 320),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        polar=dict(
            bgcolor="rgba(0,0,0,0)",
            radialaxis=dict(gridcolor="rgba(128,128,128,0.22)", linecolor="rgba(128,128,128,0.22)"),
            angularaxis=dict(gridcolor="rgba(128,128,128,0.22)", linecolor="rgba(128,128,128,0.22)"),
        ),
    )
    st.plotly_chart(fig, width="stretch", key=ctx.next_key(node, "radial"))


def render_single_stacked_bar_chart(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    labels = _as_list(p.get("labels"))
    values = _as_list(p.get("values"))
    if not labels or not values:
        st.caption("Waiting for stacked bar data...")
        return
    fig = go.Figure()
    for lbl, val in zip(labels, values):
        safe_val = val if _is_num(val) else 0
        fig.add_trace(go.Bar(name=str(lbl), y=["Total"], x=[safe_val], orientation="h"))
    fig.update_layout(
        barmode="stack",
        height=_safe_height(p.get("height"), 160),
        margin=dict(l=20, r=20, t=24, b=20),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    st.plotly_chart(fig, width="stretch", key=ctx.next_key(node, "sstack"))


def render_scatter_chart(node: Dict[str, Any], ctx: RenderContext) -> None:
    p = node["props"]
    datasets = _as_list(p.get("datasets"))
    if not datasets:
        st.caption("Waiting for scatter plot data...")
        return
    fig = go.Figure()
    for ds in datasets:
        dp = ds.get("props", ds) if isinstance(ds, dict) else {}
        if not isinstance(dp, dict):
            continue
        pts = _as_list(dp.get("points"))
        xs, ys, zs = [], [], []
        for pt in pts:
            pp = pt.get("props", pt) if isinstance(pt, dict) else {}
            if not isinstance(pp, dict):
                continue
            xs.append(pp.get("x"))
            ys.append(pp.get("y"))
            if pp.get("z") is not None:
                zs.append(pp.get("z"))
        marker = (
            dict(size=_normalize_bubble_sizes(zs), sizemode="diameter")
            if len(zs) == len(xs) and zs
            else dict(size=10)
        )
        fig.add_trace(go.Scatter(name=str(dp.get("name") or "Series"), x=xs, y=ys, mode="markers", marker=marker))
    _apply_layout(fig, p.get("xLabel"), p.get("yLabel"), p.get("height"))
    st.plotly_chart(fig, width="stretch", key=ctx.next_key(node, "scatter"))


def render_noop_helper(_node: Dict[str, Any], _ctx: RenderContext) -> None:
    return None


CHART_RENDERERS = {
    "BarChart": render_bar_chart,
    "HorizontalBarChart": render_horizontal_bar_chart,
    "LineChart": render_line_chart,
    "AreaChart": render_area_chart,
    "RadarChart": render_radar_chart,
    "PieChart": render_pie_chart,
    "RadialChart": render_radial_chart,
    "SingleStackedBarChart": render_single_stacked_bar_chart,
    "ScatterChart": render_scatter_chart,
    "Series": render_noop_helper,
    "Slice": render_noop_helper,
    "Point": render_noop_helper,
    "ScatterSeries": render_noop_helper,
}
