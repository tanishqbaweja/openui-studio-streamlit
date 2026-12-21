"""Unit tests for Plotly chart spec fidelity (stackGroups, semiCircular PieChart, normalized bubbles, safe height)."""

from openui_streamlit.renderers import charts as charts_mod


class _DummyCtx:
    def __init__(self) -> None:
        self.n = 0

    def next_key(self, _node, role: str) -> str:
        self.n += 1
        return f"{role}_{self.n}"


def _capture_fig(fn, node):
    figs = []
    orig = charts_mod.st.plotly_chart
    charts_mod.st.plotly_chart = lambda fig, **_kw: figs.append(fig)
    try:
        fn(node, _DummyCtx())
    finally:
        charts_mod.st.plotly_chart = orig
    assert len(figs) == 1
    return figs[0]


def test_safe_height_and_bubble_normalization() -> None:
    assert charts_mod._safe_height("420") == 420
    assert charts_mod._safe_height(50) == 120
    assert charts_mod._safe_height(9999) == 900
    assert charts_mod._safe_height("bad", 300) == 300
    norm = charts_mod._normalize_bubble_sizes([0, 500, 10000])
    assert min(norm) == 8.0
    assert max(norm) == 34.0
    assert charts_mod._normalize_bubble_sizes([5, 5]) == [14.0, 14.0]


def test_bar_chart_honors_stack_groups() -> None:
    fig = _capture_fig(
        charts_mod.render_bar_chart,
        {
            "props": {
                "labels": ["Q1", "Q2"],
                "series": [
                    {"props": {"category": "Ent", "values": [10, 20]}},
                    {"props": {"category": "SMB", "values": [5, 10]}},
                    {"props": {"category": "Plan", "values": [18, 25]}},
                ],
                "stackGroups": {"Ent": "actual", "SMB": "actual", "Plan": "plan"},
            }
        },
    )
    assert fig.layout.barmode == "group"
    assert fig.data[0].offsetgroup == "actual"
    assert fig.data[1].offsetgroup == "actual"
    assert list(fig.data[1].base) == [10.0, 20.0]
    assert fig.data[2].offsetgroup == "plan"


def test_pie_chart_semicircular_adds_transparent_half_arc() -> None:
    fig = _capture_fig(
        charts_mod.render_pie_chart,
        {
            "props": {
                "labels": ["A", "B"],
                "values": [60, 40],
                "appearance": "semiCircular",
            }
        },
    )
    pie = fig.data[0]
    assert pie.rotation in (-90, 270)
    assert pie.sort is False
    assert list(pie.values) == [60, 40, 100.0]
    assert pie.marker.colors[-1] == "rgba(0,0,0,0)"


def test_scatter_chart_normalizes_extreme_z_and_radar_has_polar_grid() -> None:
    sc = _capture_fig(
        charts_mod.render_scatter_chart,
        {
            "props": {
                "datasets": [
                    {
                        "props": {
                            "name": "Accounts",
                            "points": [
                                {"props": {"x": 1, "y": 10, "z": 10}},
                                {"props": {"x": 2, "y": 20, "z": 50000}},
                            ],
                        }
                    }
                ]
            }
        },
    )
    assert list(sc.data[0].marker.size) == [8.0, 34.0]
    rd = _capture_fig(
        charts_mod.render_radar_chart,
        {"props": {"labels": ["A", "B", "C"], "series": [{"props": {"category": "X", "values": [1, 2, 3]}}]}},
    )
    assert rd.layout.polar.radialaxis.gridcolor == "rgba(128,128,128,0.22)"


def test_charts_handle_height_bool_values_and_nonlist_streaming_props() -> None:
    hbar = _capture_fig(
        charts_mod.render_horizontal_bar_chart,
        {"props": {"labels": ["A"], "series": [{"props": {"category": "S", "values": [10]}}], "height": 410}},
    )
    assert hbar.layout.height == 410

    bar = _capture_fig(
        charts_mod.render_bar_chart,
        {
            "props": {
                "labels": ["Q1"],
                "series": [{"props": {"category": "A", "values": [True]}}, {"props": {"category": "B", "values": [5]}}],
                "stackGroups": {"A": "g", "B": "g"},
            }
        },
    )
    assert list(bar.data[0].y) == [0.0]
    assert list(bar.data[1].base) == [0.0]

    sc = _capture_fig(
        charts_mod.render_scatter_chart,
        {
            "props": {
                "height": 380,
                "datasets": [{"props": {"name": "D", "points": ["bad", {"props": {"x": 1, "y": 2}}]}}],
            }
        },
    )
    assert sc.layout.height == 380

    pie_zero = _capture_fig(
        charts_mod.render_pie_chart,
        {"props": {"labels": ["A", "B", "Extra"], "values": [0, "bad"], "appearance": "semiCircular"}},
    )
    assert len(pie_zero.data[0].labels) == 2

    # Non-list values/labels mid-stream should never crash
    assert charts_mod._extract_series([{"props": {"category": "X", "values": "oops"}}])[0]["values"] == []
    assert charts_mod._as_list("not-a-list") == []


def test_charts_guard_non_finite_values_and_negative_semipie() -> None:
    assert charts_mod._safe_height(float("inf"), 300) == 300
    assert charts_mod._safe_height(float("nan"), 300) == 300
    assert charts_mod._is_num(float("inf")) is False
    assert charts_mod._is_num(float("-inf")) is False
    assert charts_mod._normalize_bubble_sizes([float("inf"), 10, 20]) == [8.0, 21.0, 34.0]

    bar = _capture_fig(
        charts_mod.render_bar_chart,
        {
            "props": {
                "labels": ["Q1"],
                "series": [
                    {"props": {"category": "A", "values": [float("inf")]}},
                    {"props": {"category": "B", "values": [12]}},
                ],
                "stackGroups": {"A": "g", "B": "g"},
            }
        },
    )
    assert list(bar.data[0].y) == [0.0]
    assert list(bar.data[1].base) == [0.0]

    pie_neg = _capture_fig(
        charts_mod.render_pie_chart,
        {"props": {"labels": ["A", "B", "Bad"], "values": [60, 40, -15], "appearance": "semiCircular"}},
    )
    assert list(pie_neg.data[0].values) == [60.0, 40.0, 0.0, 100.0]


def test_radar_aligns_partial_stream_and_all_charts_honor_height() -> None:
    rd = _capture_fig(
        charts_mod.render_radar_chart,
        {
            "props": {
                "height": 420,
                "labels": ["A", "B", "C"],
                "series": [{"props": {"category": "S", "values": [10, 20]}}],
            }
        },
    )
    assert rd.layout.height == 420
    assert list(rd.data[0].theta) == ["A", "B", "A"]
    assert list(rd.data[0].r) == [10, 20, 10]

    pie = _capture_fig(charts_mod.render_pie_chart, {"props": {"labels": ["A"], "values": [10], "height": 280}})
    assert pie.layout.height == 280

    rad = _capture_fig(charts_mod.render_radial_chart, {"props": {"labels": ["A"], "values": [10], "height": 300}})
    assert rad.layout.height == 300

    ss = _capture_fig(
        charts_mod.render_single_stacked_bar_chart,
        {"props": {"labels": ["Ok", "Bad"], "values": [12, True], "height": 210}},
    )
    assert ss.layout.height == 210
    assert list(ss.data[0].x) == [12]
    assert list(ss.data[1].x) == [0]


def test_charts_reject_boolean_height_and_bubble_sizes() -> None:
    assert charts_mod._safe_height(True, default=320) == 320
    assert charts_mod._safe_height(False, default=320) == 320
    assert charts_mod._normalize_bubble_sizes([True, 10]) == [8.0, 34.0]
    rad = _capture_fig(
        charts_mod.render_radial_chart,
        {"props": {"labels": ["A", "B", "C"], "values": [10, True, float("nan"), 99]}},
    )
    assert list(rad.data[0].theta) == ["A", "B", "C"]
    assert list(rad.data[0].r) == [10.0, 0.0, 0.0]
    radar = _capture_fig(
        charts_mod.render_radar_chart,
        {"props": {"labels": ["A", "B", "C"], "series": [{"props": {"category": "S", "values": [5, True, float("nan")]}}]}},
    )
    assert list(radar.data[0].r) == [5.0, 0.0, 0.0, 5.0]
