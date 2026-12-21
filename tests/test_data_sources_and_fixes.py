"""Unit tests for data_sources() provenance tracer, AreaChart fill modes, and Table label deduplication."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from demo.scenarios import SCENARIO_REVENUE_OPS
from openui_streamlit import data_sources, openui_library
from openui_streamlit.lang_core import create_parser
from openui_streamlit.renderers import charts as charts_mod
from openui_streamlit.renderers import data_display as dd_mod


def test_data_sources_traces_queries_and_state_variables() -> None:
    parser = create_parser(openui_library.to_json_schema(), openui_library.root)
    parsed = parser.parse(SCENARIO_REVENUE_OPS)
    lineage = data_sources(parsed)
    assert lineage is not None
    assert "$filter" in lineage["stateVariables"]
    assert "$sortBy" in lineage["stateVariables"]
    assert any(q["tool"] == "get_accounts" for q in lineage["queries"])
    assert "root" in lineage["components"]
    assert data_sources(None) is None


def test_area_chart_uses_tozeroy_and_stackgroup(monkeypatch) -> None:
    captured = []
    monkeypatch.setattr(charts_mod.st, "plotly_chart", lambda fig, **_kw: captured.append(fig))

    class _Ctx:
        def next_key(self, _n, role):
            return f"k_{role}"

    charts_mod.render_area_chart(
        {
            "props": {
                "labels": ["Q1", "Q2"],
                "series": [
                    {"props": {"category": "A", "values": [10, 20]}},
                    {"props": {"category": "B", "values": [5, 8]}},
                ],
                "variant": "natural",
            }
        },
        _Ctx(),  # type: ignore[arg-type]
    )
    assert captured[0].data[0].fill == "tozeroy"
    assert captured[0].data[1].fill == "tozeroy"

    charts_mod.render_area_chart(
        {
            "props": {
                "labels": ["Q1", "Q2"],
                "series": [
                    {"props": {"category": "A", "values": [10, 20]}},
                    {"props": {"category": "B", "values": [5, 8]}},
                ],
                "variant": "stacked",
            }
        },
        _Ctx(),  # type: ignore[arg-type]
    )
    assert captured[1].data[0].stackgroup == "one"
    assert captured[1].data[1].stackgroup == "one"


def test_table_deduplicates_identical_column_labels(monkeypatch) -> None:
    captured = []
    monkeypatch.setattr(dd_mod.st, "dataframe", lambda df, **_kw: captured.append(df))

    dd_mod.render_table(
        {
            "props": {
                "columns": [
                    {"props": {"label": "Value", "data": [1, 2]}},
                    {"props": {"label": "Value", "data": [3, 4]}},
                ]
            }
        },
        None,  # type: ignore[arg-type]
    )
    assert list(captured[0].columns) == ["Value", "Value (2)"]


def test_round_handles_extreme_decimals_without_overflow() -> None:
    from openui_streamlit.lang_core.builtins import _fn_ceil, _fn_floor, _fn_round
    import math

    assert _fn_round({"number": 12.345, "decimals": 2}) == 12.35
    assert _fn_round({"number": 12.345, "decimals": 999}) == 12.345
    assert _fn_round({"number": 12.345, "decimals": -999}) == 12.345
    assert _fn_round({"number": [1.5, 2.5], "decimals": float("inf")}) == [1.5, 2.5]
    assert _fn_floor({"number": 3.9}) == 3
    assert _fn_floor({"number": float("nan")}) == 0
    assert math.isinf(_fn_floor({"number": float("inf")})) and _fn_floor({"number": float("inf")}) > 0
    assert _fn_ceil({"number": 3.1}) == 4
    assert _fn_ceil({"number": float("nan")}) == 0
    assert math.isinf(_fn_ceil({"number": float("-inf")})) and _fn_ceil({"number": float("-inf")}) < 0


def test_data_display_renderers_guard_non_list_streaming_props() -> None:
    dd_mod.render_tag_block({"props": {"tags": "abc"}}, None)  # type: ignore[arg-type]
    dd_mod.render_tag_block({"props": {"tags": 42}}, None)  # type: ignore[arg-type]
    dd_mod.render_entity_list({"props": {"rows": 42}}, None)  # type: ignore[arg-type]
    dd_mod.render_list_block({"props": {"items": "oops"}}, None)  # type: ignore[arg-type]
    dd_mod.render_follow_up_block({"props": {"items": 123}}, None)  # type: ignore[arg-type]


def test_forms_option_cards_and_buttons_guard_non_list_streaming_props() -> None:
    from openui_streamlit.renderers import forms as forms_mod

    forms_mod.render_option_cards({"props": {"items": "partial"}}, None)  # type: ignore[arg-type]
    forms_mod.render_option_cards({"props": {"items": 99}}, None)  # type: ignore[arg-type]
    forms_mod.render_buttons({"props": {"buttons": "partial"}}, None)  # type: ignore[arg-type]
    forms_mod.render_buttons({"props": {"buttons": 99}}, None)  # type: ignore[arg-type]


def test_trigger_action_sync_retains_and_settles_task_in_running_loop() -> None:
    import asyncio
    from openui_streamlit.lang_core import RendererRuntime

    events = []

    async def _run() -> None:
        rt = RendererRuntime(library=openui_library, on_action=lambda ev: events.append(ev))
        rt.update('root = Card([CardHeader("OK")])', is_streaming=False)
        rt.trigger_action_sync("Approve", action={"type": "continue_conversation", "context": "ok"})
        assert len(rt._pending_action_tasks) <= 1
        await rt.settled()
        assert len(rt._pending_action_tasks) == 0

    asyncio.run(_run())
    assert len(events) == 1
    assert events[0]["humanFriendlyMessage"] == "Approve"


def test_open_url_rejects_unsafe_schemes() -> None:
    from openui_streamlit.streamlit_renderer import _is_safe_http_url

    assert _is_safe_http_url("https://github.com/thesysdev/openui") is True
    assert _is_safe_http_url("http://127.0.0.1:3000/demo") is True
    assert _is_safe_http_url("javascript:alert(1)") is False
    assert _is_safe_http_url("data:text/html,<script>alert(1)</script>") is False
    assert _is_safe_http_url("file:///etc/passwd") is False
    assert _is_safe_http_url("https://") is False


def test_library_extend_prunes_removed_component_groups_and_keeps_id() -> None:
    ext = openui_library.extend(remove=["Carousel", "Modal"])
    assert ext.id == openui_library.id
    grouped_names = {c for g in ext.component_groups for c in g.get("components", [])}
    assert "Carousel" not in grouped_names
    assert "Modal" not in grouped_names


def test_evaluate_element_inline_handles_deeply_nested_props() -> None:
    from openui_streamlit.lang_core.evaluator import _evaluate_element_inline

    el = {
        "type": "element",
        "typeName": "Card",
        "partial": False,
        "hasDynamicProps": True,
        "props": {
            "meta": {
                "levels": [
                    {
                        "deep": [
                            {"k": "StateRef", "n": "$tag"},
                            {"k": "Num", "v": 42},
                        ]
                    }
                ]
            }
        },
    }
    ctx = {"getState": lambda name: "VIP" if name == "$tag" else None, "resolveRef": lambda _: None}
    out = _evaluate_element_inline(el, ctx, openui_library)
    assert out["props"]["meta"]["levels"][0]["deep"] == ["VIP", 42]


def test_editable_table_deduplicates_duplicate_column_headers(monkeypatch) -> None:
    import streamlit as st
    from openui_streamlit.renderers import RenderContext
    from openui_streamlit.renderers.data_display import render_editable_table

    captured = {}

    def _fake_editor(df, **_kwargs):
        captured["cols"] = list(df.columns)
        captured["rows"] = df.to_dict(orient="records")
        return df

    monkeypatch.setattr(st, "data_editor", _fake_editor)
    monkeypatch.setattr(st, "button", lambda *_a, **_kw: False)

    ctx = RenderContext(runtime=None, key_prefix="t_ed", renderers={})  # type: ignore[arg-type]
    node = {
        "typeName": "EditableTable",
        "props": {
            "name": "dup_tbl",
            "columns": [{"header": "Amount"}, {"header": "Amount"}],
            "data": [{"values": [10, 20]}],
        },
    }
    render_editable_table(node, ctx)
    assert captured["cols"] == ["Amount", "Amount (2)"]
    assert captured["rows"] == [{"Amount": 10, "Amount (2)": 20}]


def test_ecmascript_to_number_and_loose_eq_reject_signed_hex_underscores_and_py_inf():
    import math

    from openui_streamlit.lang_core.ecmascript import js_loose_eq, to_number

    assert to_number("0x10") == 16
    assert to_number("0b101") == 5
    assert to_number("0o17") == 15
    assert to_number("+0x10") == 0
    assert to_number("-0x10") == 0
    assert to_number("1_000") == 0
    assert to_number("inf") == 0
    assert to_number("infinity") == 0
    assert math.isinf(to_number("Infinity")) and to_number("Infinity") > 0
    assert math.isinf(to_number("-Infinity")) and to_number("-Infinity") < 0
    assert js_loose_eq("+0x10", 16) is False
    assert js_loose_eq("-0x10", -16) is False
    assert js_loose_eq("1_000", 1000) is False
    assert js_loose_eq("inf", math.inf) is False
    assert js_loose_eq("0x10", 16) is True
    assert js_loose_eq("1.5e2", 150) is True


def test_forms_clamp_textarea_rows_and_normalize_reversed_date_ranges(monkeypatch):
    import datetime

    import streamlit as st

    from openui_streamlit.renderers.context import RenderContext
    from openui_streamlit.renderers.forms import render_date_picker, render_text_area

    heights = []
    date_values = []

    monkeypatch.setattr(st, "text_area", lambda **_kw: heights.append(_kw["height"]))
    monkeypatch.setattr(st, "date_input", lambda **_kw: (date_values.append(_kw["value"]) or _kw["value"]))
    monkeypatch.setattr(st, "empty", lambda: type("_Slot", (), {"error": lambda *_a: None, "empty": lambda *_a: None})())

    class _DummyCtx(RenderContext):
        def __init__(self):
            super().__init__(runtime=None, key_prefix="t_forms", renderers={})  # type: ignore[arg-type]

        def resolve_field(self, name, value_ref, _kind, default_val=None):
            return {"value": value_ref if value_ref is not None else default_val, "setValue": lambda _v: None}

        def sync_widget_state(self, _wkey, _val):
            return None

        def register_validator(self, _form_name, _fn):
            return None

    ctx = _DummyCtx()
    render_text_area({"typeName": "TextArea", "props": {"name": "a", "rows": 10000}}, ctx)
    render_text_area({"typeName": "TextArea", "props": {"name": "b", "rows": True}}, ctx)
    render_text_area({"typeName": "TextArea", "props": {"name": "c", "rows": -5}}, ctx)
    assert heights == [840, 84, 80]

    render_date_picker(
        {"typeName": "DatePicker", "props": {"name": "rng", "mode": "range", "value": ["2026-12-31", "2026-01-01"]}},
        ctx,
    )
    assert date_values == [(datetime.date(2026, 1, 1), datetime.date(2026, 12, 31))]


def test_trigger_action_sync_reports_background_task_exception_to_on_error():
    import asyncio

    from openui_streamlit.lang_core import RendererRuntime
    from openui_streamlit.standard_library import openui_library

    captured = []

    def _bad_handler(_ev):
        raise RuntimeError("async action boom")

    rt = RendererRuntime(
        library=openui_library,
        on_action=_bad_handler,
        on_error=lambda errs: captured.extend(errs),
    )

    async def _run():
        rt.trigger_action_sync("hi")
        await rt.settled()
        await asyncio.sleep(0)

    asyncio.run(_run())
    assert any(e.get("code") == "action-error" and "async action boom" in e.get("message", "") for e in captured)


def test_query_manager_clears_stale_error_preserves_data_and_cleans_orphaned_cache():
    import asyncio

    from openui_streamlit.lang_core.query_manager import QueryManager

    async def _run():
        started = {}
        gates = {}

        async def _tool(args):
            q = args["q"]
            if q == "bad":
                raise RuntimeError("boom")
            if q == "slow1" or q == "slow2":
                ev = asyncio.Event()
                gates[q] = ev
                started[q] = True
                await ev.wait()
            return {"value": q}

        qm = QueryManager({"search": _tool})

        # 1. Data-holding key "a" stays as prev_cache_key across rapid in-flight swaps slow1 -> slow2.
        qm.evaluate_queries([{"statementId": "q1", "toolName": "search", "args": {"q": "a"}, "defaults": None}])
        assert qm.get_result("q1") == {"value": "a"} or (await qm.settled(), qm.get_result("q1"))[1] == {"value": "a"}

        qm.evaluate_queries([{"statementId": "q1", "toolName": "search", "args": {"q": "slow1"}, "defaults": None}])
        await asyncio.sleep(0)
        qm.evaluate_queries([{"statementId": "q1", "toolName": "search", "args": {"q": "slow2"}, "defaults": None}])
        await asyncio.sleep(0)

        assert qm.get_result("q1") == {"value": "a"}
        assert not any("slow1" in k for k in qm._cache.keys())

        gates["slow1"].set()
        gates["slow2"].set()
        await qm.settled()
        assert qm.get_result("q1") == {"value": "slow2"}
        assert not any('"q": "a"' in k for k in qm._cache.keys())

        # 2. Switching away from a failed query clears stale error immediately before next response lands.
        qm.evaluate_queries([{"statementId": "q1", "toolName": "search", "args": {"q": "bad"}, "defaults": None}])
        await qm.settled()
        assert len(qm.get_snapshot()["__openui_errors"]) == 1

        qm.evaluate_queries([{"statementId": "q1", "toolName": "search", "args": {"q": "ok"}, "defaults": None}])
        assert qm.get_snapshot()["__openui_errors"] == []
        await qm.settled()
        assert qm.get_result("q1") == {"value": "ok"}

    asyncio.run(_run())


def test_content_and_data_display_renderer_safety_guards(monkeypatch):
    from openui_streamlit.renderers import content as content_mod
    from openui_streamlit.renderers import data_display as dd_mod
    from openui_streamlit.renderers.context import RenderContext

    img_widths = []
    md_html = []
    monkeypatch.setattr(content_mod.st, "columns", lambda spec: [__import__("contextlib").nullcontext() for _ in range(len(spec) if isinstance(spec, list) else spec)])
    monkeypatch.setattr(content_mod.st, "image", lambda _src, width=None, **_kw: img_widths.append(width))
    monkeypatch.setattr(content_mod.st, "markdown", lambda text, **_kw: md_html.append(text))

    ctx = RenderContext(runtime=None, key_prefix="t_guard", renderers={}, form_name="f")
    content_mod.render_image_text(
        {"typeName": "ImageText", "props": {"src": "https://example.com/a.png", "title": "Logo", "imageSize": 99999}},
        ctx,
    )
    assert img_widths == [512]

    content_mod.render_metric_indicator(
        {"typeName": "MetricIndicatorInline", "props": {"value": "$100", "trend": {"direction": "up", "value": "+12.5%"}}},
        ctx,
    )
    assert "+12.5%" in md_html[-1]
    assert "%%" not in md_html[-1]

    captured_cfg = {}
    monkeypatch.setattr(dd_mod.st, "data_editor", lambda df, column_config=None, **_kw: (captured_cfg.update(column_config or {}), df)[1])
    monkeypatch.setattr(dd_mod.st, "button", lambda *_a, **_kw: True)
    monkeypatch.setattr(dd_mod.st.column_config, "SelectboxColumn", lambda label, options=None: ("select", label, options))
    dd_mod.render_editable_table(
        {
            "typeName": "EditableTable",
            "props": {
                "name": "tbl",
                "columns": [{"header": "Status", "type": "select", "options": [{"value": "open"}, {"value": None}, {"label": "missing"}]}],
                "data": [{"values": ["open"]}],
            },
        },
        ctx,
    )
    assert captured_cfg["Status"] == ("select", "Status", ["open"])


def test_cli_tool_template_declares_state_and_check_catches_bad_bundle(tmp_path, capsys):
    import json

    from openui_streamlit.cli import INIT_TEMPLATES, main as cli_main

    _title, tool_prog = INIT_TEMPLATES["tool"]
    assert '$targetId = ""' in tool_prog

    bad = tmp_path / "broken_bundle.oui"
    bad.write_text(']]>openui:{"version": 1, "program": "root = Stack([])"', encoding="utf-8")
    rc = cli_main(["check", str(bad)])
    assert rc == 1
    report = json.loads(capsys.readouterr().out)
    assert any(e.get("code") == "parse-failed" for e in report["errors"])


def test_streamlit_renderer_stable_lib_sig_clears_stale_errors_and_validation_overflow(monkeypatch):
    from openui_streamlit import define_component, openui_library, render_openui
    from openui_streamlit.lang_core.validation import validate_field
    from openui_streamlit import streamlit_renderer as sr

    fake_state = {}
    monkeypatch.setattr(sr.st, "session_state", fake_state)
    monkeypatch.setattr(sr.st, "caption", lambda *_a, **_kw: None)
    monkeypatch.setattr(sr.st, "expander", lambda *_a, **_kw: __import__("contextlib").nullcontext())
    monkeypatch.setattr(sr.st, "link_button", lambda *_a, **_kw: None)

    def _boom(_n, _c):
        raise RuntimeError("boom-render")

    def _ok(_n, _c):
        return None

    lib_bad = openui_library.extend(add=[define_component("XCustom", {"type": "object", "properties": {}}, renderer=_boom)])
    lib_ok = openui_library.extend(add=[define_component("XCustom", {"type": "object", "properties": {}}, renderer=_ok)])

    r1 = render_openui("root = Stack([XCustom()])", library=lib_bad, key="k_stab", show_errors=True)
    rt1 = r1["runtime"]
    assert any(e.get("code") == "render-error" for e in r1["errors"])

    # Inline extend() with identical component/function/action shape reuses runtime & clears stale render error.
    recovered_errs = []
    r2 = render_openui("root = Stack([XCustom()])", library=lib_ok, key="k_stab", on_error=recovered_errs.append, show_errors=True)
    assert r2["runtime"] is rt1
    assert r2["errors"] == []
    assert recovered_errs == [[]]

    # validate_field guards inf in minLength/maxLength without raising OverflowError.
    assert validate_field("abc", [{"type": "minLength", "arg": float("inf")}]) is None
    assert validate_field("abc", [{"type": "maxLength", "arg": float("inf")}]) is None


def test_evaluator_preserves_library_in_ternary_and_guards_unicode_digit_member():
    from openui_streamlit import openui_library
    from openui_streamlit.lang_core.evaluator import evaluate

    # Unicode superscript "²" satisfies str.isdigit() in Python but crashes int() if not guarded with isascii().
    mem_node = {"k": "Member", "obj": {"k": "Arr", "els": [{"k": "Arr", "els": [{"k": "Num", "v": 1}]}]}, "field": "²"}
    ctx = {"getState": lambda n: "live" if n == "$v" else None, "resolveRef": lambda _: None}
    assert evaluate(mem_node, ctx, openui_library) == [None]

    # Ternary and Arr forward library so inline components with mappedProps evaluate cleanly inside @Each / branches.
    ternary_node = {
        "k": "Ternary",
        "cond": {"k": "Bool", "v": True},
        "then": {
            "k": "Comp",
            "name": "Tag",
            "args": [],
            "mappedProps": {"text": {"k": "StateRef", "n": "$v"}},
        },
        "else": {"k": "Null"},
    }
    res = evaluate(ternary_node, ctx, openui_library)
    assert isinstance(res, dict) and res["typeName"] == "Tag" and res["props"]["text"] == "live"


def test_forms_skip_none_option_values_in_select_radio_and_chips(monkeypatch):
    import streamlit as st
    from openui_streamlit.renderers.context import RenderContext
    from openui_streamlit.renderers.forms import render_chips, render_radio_group, render_select

    seen = {}
    monkeypatch.setattr(st, "selectbox", lambda **kw: seen.__setitem__("select", kw["options"]))
    monkeypatch.setattr(st, "radio", lambda **kw: seen.__setitem__("radio", kw["options"]))
    monkeypatch.setattr(st, "pills", lambda **kw: (seen.__setitem__("chips", kw["options"]) or None))
    monkeypatch.setattr(st, "empty", lambda: type("_Slot", (), {"error": lambda *_a: None, "empty": lambda *_a: None})())

    class _Ctx(RenderContext):
        def __init__(self):
            super().__init__(runtime=None, key_prefix="none_opts", renderers={}, form_name="f")  # type: ignore[arg-type]
            self._store = {}

        def resolve_field(self, name, val, *_a, **_kw):
            return {"value": self._store.get(name), "setValue": lambda v: self._store.__setitem__(name, v)}

        def sync_widget_state(self, *_a, **_kw):
            return None

        def register_validator(self, *_a, **_kw):
            return None

    ctx = _Ctx()
    items = [
        {"props": {"value": None, "label": "Streaming"}},
        {"props": {"value": "pro", "label": "Pro"}},
    ]
    render_select({"typeName": "Select", "props": {"name": "s", "items": items}}, ctx)
    render_radio_group({"typeName": "RadioGroup", "props": {"name": "r", "items": items}}, ctx)
    render_chips({"typeName": "Chips", "props": {"name": "c", "items": items}}, ctx)
    assert seen == {"select": ["pro"], "radio": ["pro"], "chips": ["pro"]}
